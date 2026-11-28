"""Vector search over chunk embeddings stored in the database.

There is no separate index file any more: each ``Chunk`` row carries its own
embedding, so the database *is* the vector store and it can live on a managed
Postgres when the API runs serverless.

* SQLite: embeddings are float32 bytes; search loads the (already filtered)
  candidate vectors and ranks them with one numpy matmul.  Exact cosine search
  over a personal library (a few thousand chunks) takes single-digit milliseconds.
* Postgres: embeddings are pgvector ``vector`` values; search is one SQL query
  ordered by the ``<=>`` cosine-distance operator, with the subject/document
  filters applied in the same query.

Vectors are L2-normalised by the embedders, so the score is cosine similarity in
both cases (and equals the inner product the old FAISS index reported).  Only
vectors produced by the *current* embedding model are searched; after switching
model, ``POST /documents/reindex`` re-embeds everything.
"""
from __future__ import annotations

import numpy as np
from pgvector.sqlalchemy import Vector
from sqlalchemy import func, select, type_coerce
from sqlalchemy.orm import Session

from ..models import Chunk, Document


def _is_postgres(db: Session) -> bool:
    return db.get_bind().dialect.name == "postgresql"


def to_db(vec: np.ndarray, db: Session):
    v = np.ascontiguousarray(np.asarray(vec, dtype="float32").reshape(-1))
    return v.tolist() if _is_postgres(db) else v.tobytes()


def from_db(raw) -> np.ndarray:
    if isinstance(raw, (bytes, bytearray, memoryview)):
        return np.frombuffer(bytes(raw), dtype="float32")
    return np.asarray(raw, dtype="float32")


def store(db: Session, chunks: list[Chunk], vectors: np.ndarray, *, model: str) -> None:
    """Attach ``vectors[i]`` to ``chunks[i]`` (flushes, does not commit)."""
    for chunk, vec in zip(chunks, vectors, strict=True):
        chunk.embedding = to_db(vec, db)
        chunk.embedding_model = model
    db.flush()


def _scope(stmt, *, model: str, subject: str | None, document_ids: list[int] | None):
    stmt = stmt.where(Chunk.embedding.is_not(None), Chunk.embedding_model == model)
    if document_ids:
        stmt = stmt.where(Chunk.document_id.in_(document_ids))
    if subject:
        stmt = stmt.join(Document, Document.id == Chunk.document_id).where(Document.subject == subject)
    return stmt


def search(
    db: Session,
    query: np.ndarray,
    k: int,
    *,
    model: str,
    subject: str | None = None,
    document_ids: list[int] | None = None,
) -> list[tuple[int, float]]:
    """Top-``k`` ``(chunk_id, cosine_similarity)`` among chunks embedded by ``model``."""
    if k <= 0:
        return []
    q = np.asarray(query, dtype="float32").reshape(-1)

    if _is_postgres(db):
        # The column is declared as a LargeBinary variant, so give SQLAlchemy the pgvector
        # type explicitly to get the ``<=>`` operator and vector binding.
        dist = type_coerce(Chunk.embedding, Vector()).cosine_distance(q.tolist())
        stmt = _scope(select(Chunk.id, dist), model=model, subject=subject, document_ids=document_ids)
        rows = db.execute(stmt.order_by(dist).limit(k)).all()
        return [(int(cid), float(1.0 - d)) for cid, d in rows]

    stmt = _scope(select(Chunk.id, Chunk.embedding), model=model, subject=subject, document_ids=document_ids)
    rows = db.execute(stmt).all()
    if not rows:
        return []
    ids = np.fromiter((r[0] for r in rows), dtype="int64", count=len(rows))
    mat = np.stack([from_db(r[1]) for r in rows])
    if mat.shape[1] != q.shape[0]:  # defensive: a stale vector of another dimension slipped through
        return []
    scores = mat @ q
    k = min(k, len(rows))
    top = np.argpartition(-scores, k - 1)[:k]
    top = top[np.argsort(-scores[top])]
    return [(int(ids[i]), float(scores[i])) for i in top]


def count_indexed(db: Session, *, model: str) -> int:
    """How many chunks carry a vector from the current model (the "index size")."""
    stmt = select(func.count(Chunk.id)).where(Chunk.embedding.is_not(None), Chunk.embedding_model == model)
    return int(db.execute(stmt).scalar() or 0)
