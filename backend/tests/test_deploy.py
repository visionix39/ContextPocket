"""Pieces added for the serverless deployment: DB-backed vector search, the
OpenAI-compatible LLM client and the settings helpers.  The whole suite also runs
against Postgres + pgvector when ``CP_DATABASE_URL`` points at one."""
from __future__ import annotations

import json

import httpx
import numpy as np

from app.config import normalise_database_url
from app.services.llm import LLMClient, normalise_llm_base_url

MD = b"# Dropout\n\nDropout randomly zeroes activations during training to reduce overfitting.\n"
MD2 = b"# Kernels\n\nA convolution kernel slides over the image and produces a feature map.\n"


def _upload(client, name, body, subject):
    r = client.post("/documents", files={"file": (name, body)}, data={"subject": subject})
    assert r.status_code == 201, r.text
    return r.json()


def _search(client, q, k=5, subject=None):
    body = {"query": q, "k": k}
    if subject:
        body["subject"] = subject
    r = client.post("/search", json=body)
    assert r.status_code == 200, r.text
    return r.json()["hits"]


# --- settings helpers ----------------------------------------------------------

def test_database_url_is_normalised_for_psycopg():
    assert normalise_database_url("postgres://u:p@h/db").startswith("postgresql+psycopg://u:p@h/db")
    assert normalise_database_url("postgresql://u:p@h/db?sslmode=require") == "postgresql+psycopg://u:p@h/db?sslmode=require"
    assert normalise_database_url("sqlite:///x.db") == "sqlite:///x.db"
    assert normalise_database_url("postgresql+psycopg://u@h/db") == "postgresql+psycopg://u@h/db"


def test_llm_base_url_gets_v1_only_when_bare():
    assert normalise_llm_base_url("http://localhost:11434") == "http://localhost:11434/v1"
    assert normalise_llm_base_url("http://localhost:11434/v1/") == "http://localhost:11434/v1"
    assert normalise_llm_base_url("https://api.groq.com/openai/v1") == "https://api.groq.com/openai/v1"


# --- vector search in the database --------------------------------------------

def test_embeddings_are_stored_with_chunks_and_counted(client):
    d = _upload(client, "dropout.md", MD, "Deep Learning")
    h = client.get("/health").json()
    assert h["index_size"] == h["chunks"] == d["chunk_count"] >= 1
    assert h["database"] in ("sqlite", "postgresql")


def test_search_filters_by_subject_before_ranking(client):
    _upload(client, "dropout.md", MD, "Deep Learning")
    _upload(client, "kernels.md", MD2, "Vision")
    hits = _search(client, "dropout overfitting")
    assert hits and hits[0]["subject"] == "Deep Learning"
    only_vision = _search(client, "dropout overfitting", subject="Vision")
    assert only_vision and all(hit["subject"] == "Vision" for hit in only_vision)
    assert _search(client, "dropout", subject="Nope") == []


def test_vectors_from_another_model_are_ignored_until_reindex(client):
    from app.db import SessionLocal
    from app.models import Chunk

    _upload(client, "dropout.md", MD, "Deep Learning")
    with SessionLocal() as db:
        db.query(Chunk).update({Chunk.embedding_model: "some-older-model"})
        db.commit()
    assert client.get("/health").json()["index_size"] == 0
    assert _search(client, "dropout", k=3) == []
    n = client.post("/documents/reindex").json()["reindexed_chunks"]
    assert n >= 1
    assert client.get("/health").json()["index_size"] == n
    assert _search(client, "dropout", k=3)


def test_scores_are_cosine_similarity(client):
    from app.db import SessionLocal
    from app.models import Chunk
    from app.services import vectorstore
    from app.services.embeddings import get_embedder

    _upload(client, "dropout.md", MD, "Deep Learning")
    emb = get_embedder()
    q = emb.encode_query("dropout zeroes activations")
    with SessionLocal() as db:
        ranked = vectorstore.search(db, q, 3, model=emb.name)
        assert ranked
        cid, score = ranked[0]
        vec = vectorstore.from_db(db.get(Chunk, cid).embedding)
        assert abs(float(vec @ q) - score) < 1e-4
        assert -1.0001 <= score <= 1.0001


# --- OpenAI-compatible LLM client ------------------------------------------------

class _Resp:
    def __init__(self, status: int, payload: dict):
        self.status_code = status
        self._payload = payload

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError("boom", request=None, response=None)  # type: ignore[arg-type]


def test_llm_client_probes_models_and_sends_chat_completion(monkeypatch):
    LLMClient.forget_availability()
    seen: dict = {}

    def fake_get(url, headers=None, timeout=None):
        seen["get"] = (url, headers)
        return _Resp(200, {"object": "list", "data": [{"id": "llama3.2:3b"}, {"id": "other"}]})

    def fake_post(url, json=None, headers=None, timeout=None):
        seen["post"] = (url, json, headers)
        return _Resp(200, {"choices": [{"message": {"role": "assistant", "content": '{"items": []}'}}]})

    monkeypatch.setattr(httpx, "get", fake_get)
    monkeypatch.setattr(httpx, "post", fake_post)
    c = LLMClient()
    c.api_key = "sk-test"
    assert c.is_available() is True
    assert seen["get"][0].endswith("/v1/models") and seen["get"][1] == {"Authorization": "Bearer sk-test"}

    out = c.generate("Return JSON", temperature=0.4, json_mode=True)
    url, body, headers = seen["post"]
    assert url.endswith("/v1/chat/completions")
    assert body["model"] == c.model and body["messages"][0]["content"] == "Return JSON"
    assert body["response_format"] == {"type": "json_object"} and body["temperature"] == 0.4
    assert headers == {"Authorization": "Bearer sk-test"}
    assert json.loads(out) == {"items": []}
    LLMClient.forget_availability()


def test_llm_client_unavailable_when_model_missing_or_endpoint_down(monkeypatch):
    LLMClient.forget_availability()
    monkeypatch.setattr(httpx, "get", lambda *a, **k: _Resp(200, {"data": [{"id": "something-else"}]}))
    assert LLMClient().is_available() is False
    LLMClient.forget_availability()

    def down(*a, **k):
        raise httpx.ConnectError("refused")

    monkeypatch.setattr(httpx, "get", down)
    assert LLMClient().is_available() is False
    LLMClient.forget_availability()


def test_llm_availability_is_cached_briefly(monkeypatch):
    LLMClient.forget_availability()
    calls = {"n": 0}

    def fake_get(*a, **k):
        calls["n"] += 1
        return _Resp(200, {"data": [{"id": "llama3.2:3b"}]})

    monkeypatch.setattr(httpx, "get", fake_get)
    c = LLMClient()
    assert c.is_available() and c.is_available() and c.is_available()
    assert calls["n"] == 1
    LLMClient.forget_availability()


def test_provider_name():
    c = LLMClient()
    c.base_url = "http://localhost:11434/v1"
    assert c.provider == "ollama"
    c.base_url = "https://api.groq.com/openai/v1"
    assert c.provider == "api.groq.com"
