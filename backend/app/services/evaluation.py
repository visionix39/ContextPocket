"""Milestone 4: retrieval-quality evaluation.

A curated set of questions over the sample notes lives in
``backend/eval/retrieval_eval.jsonl`` (inside the backend so it ships with the
API wherever it is deployed).  Each item names a short phrase that a
relevant passage must contain (and the note file it comes from, as a fallback).
We run the same search the app uses and report Hit@1, Hit@3, Hit@k and MRR, plus
the per-question ranks so misses can be inspected.

The metric functions are pure so they can also score an external benchmark
(see ``scripts/evaluate.py --squad``).
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.orm import Session

from ..models import Document
from .search import search_chunks
from .support import _norm

BACKEND_DIR = Path(__file__).resolve().parents[2]
DEFAULT_EVAL_PATH = BACKEND_DIR / "eval" / "retrieval_eval.jsonl"


@dataclass
class EvalItem:
    id: str
    question: str
    expect_phrase: str
    expect_file: str | None = None
    subject: str | None = None
    answer: str | None = None


def load_eval_set(path: Path | None = None) -> list[EvalItem]:
    path = path or DEFAULT_EVAL_PATH
    items: list[EvalItem] = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            d = json.loads(line)
            items.append(EvalItem(
                id=str(d["id"]), question=d["question"], expect_phrase=d["expect_phrase"],
                expect_file=d.get("expect_file"), subject=d.get("subject"), answer=d.get("answer"),
            ))
    return items


def metrics_from_ranks(ranks: list[int | None], k: int) -> dict:
    """ranks are 1-based positions of the first relevant hit (None = not in top k)."""
    n = len(ranks)
    if n == 0:
        return {"n": 0, "k": k, "hit_at_1": None, "hit_at_3": None, "hit_at_k": None, "mrr": None}
    hit = lambda cut: sum(1 for r in ranks if r is not None and r <= cut) / n  # noqa: E731
    mrr = sum(1.0 / r for r in ranks if r is not None) / n
    return {
        "n": n, "k": k,
        "hit_at_1": round(hit(1), 3), "hit_at_3": round(hit(min(3, k)), 3), "hit_at_k": round(hit(k), 3),
        "mrr": round(mrr, 3),
    }


def evaluate_retrieval(db: Session, items: list[EvalItem], *, k: int = 5, subject: str | None = None) -> dict:
    files = {d.id: d.filename for d in db.query(Document.id, Document.filename).all()}
    ranks: list[int | None] = []
    results: list[dict] = []
    for it in items:
        hits = search_chunks(db, it.question, k=k, subject=it.subject or subject)
        phrase = _norm(it.expect_phrase)
        rank: int | None = None
        for i, h in enumerate(hits, start=1):
            if (phrase and phrase in _norm(h.text)) or (it.expect_file and files.get(h.document_id) == it.expect_file):
                rank = i
                break
        ranks.append(rank)
        results.append({
            "id": it.id, "question": it.question, "expect_phrase": it.expect_phrase, "rank": rank,
            "relevant": rank is not None,
            "top": [
                {"document_title": h.document_title, "heading": h.heading, "page": h.page, "score": h.score}
                for h in hits[:2]
            ],
        })
    out = metrics_from_ranks(ranks, k)
    out["items"] = results
    return out
