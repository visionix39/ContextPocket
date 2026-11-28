"""Application settings.

Local-first by default: uploads, the SQLite database and the embedding model cache
all live under ``DATA_DIR``.  Every value can be overridden with an environment
variable prefixed ``CP_`` (e.g. ``CP_EMBEDDING_BACKEND=model2vec``), or a
``backend/.env`` file.

Two settings switch the app from "laptop" to "serverless" mode without code changes:

* ``CP_DATABASE_URL`` (or a platform-injected ``DATABASE_URL`` / ``POSTGRES_URL``)
  points at Postgres with the pgvector extension instead of the SQLite file.
* ``CP_EMBEDDING_BACKEND=model2vec`` picks the small numpy-only embedding model
  that fits in a 250 MB serverless function (the default ONNX model needs
  onnxruntime, which does not).
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent

# Default model per embedding backend. All produce L2-normalised vectors.
DEFAULT_EMBEDDING_MODELS = {
    "fastembed": "BAAI/bge-small-en-v1.5",  # ONNX, 384-d, best quality (needs onnxruntime)
    "model2vec": "minishlab/potion-base-8M",  # static embeddings, 256-d, numpy only, ~60 MB
    "sentence-transformers": "BAAI/bge-small-en-v1.5",
    "hash": "hash-bow",  # tests / emergency fallback
}


def normalise_database_url(url: str) -> str:
    """Make hosted Postgres URLs usable by SQLAlchemy + psycopg 3.

    Neon / Heroku style ``postgres://`` and plain ``postgresql://`` both become
    ``postgresql+psycopg://``; anything else (sqlite, an explicit driver) is kept.
    """
    url = url.strip()
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CP_", env_file=".env", extra="ignore")

    app_name: str = "ContextPocket"
    data_dir: Path = BACKEND_DIR / "data"

    # Database. None -> SQLite file under data_dir. Postgres needs the pgvector extension
    # (created automatically on startup when the role is allowed to).
    database_url: str | None = None

    # Embeddings: "fastembed" (default, ONNX) | "model2vec" (numpy only, serverless) |
    # "sentence-transformers" (torch) | "hash" (tests). Model defaults per backend above.
    embedding_backend: str = "fastembed"
    embedding_model: str | None = None

    # Chunking (characters). ~900 chars is roughly 200 tokens.
    chunk_size: int = 900
    chunk_overlap: int = 150

    # Optional LLM: any OpenAI-compatible chat endpoint. Defaults to a local Ollama.
    # Retrieval, extractive answers and rule-based questions all work without one.
    llm_base_url: str = "http://localhost:11434/v1"
    llm_api_key: str | None = None
    llm_model: str = "llama3.2:3b"
    llm_timeout_s: float = 90.0

    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    # -- derived ------------------------------------------------------------
    @property
    def resolved_database_url(self) -> str:
        url = self.database_url or os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL")
        if not url:
            return f"sqlite:///{self.sqlite_path}"
        return normalise_database_url(url)

    @property
    def is_postgres(self) -> bool:
        return self.resolved_database_url.startswith("postgresql")

    @property
    def resolved_embedding_model(self) -> str:
        return self.embedding_model or DEFAULT_EMBEDDING_MODELS.get(self.embedding_backend, "BAAI/bge-small-en-v1.5")

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def models_dir(self) -> Path:
        return self.data_dir / "models"

    @property
    def sqlite_path(self) -> Path:
        return self.data_dir / "contextpocket.db"

    def ensure_dirs(self) -> None:
        self.uploads_dir.mkdir(parents=True, exist_ok=True)
        self.models_dir.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_dirs()
    return settings
