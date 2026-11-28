from __future__ import annotations

from sqlalchemy.orm import Session, joinedload

from ..models import Chunk
from ..schemas import SearchHit
from . import vectorstore
from .embeddings import get_embedder


def search_chunks(
    db: Session,
    query: str,
    k: int = 6,
    document_ids: list[int] | None = None,
    subject: str | None = None,
) -> list[SearchHit]:
    """Semantic search over chunks, filtered by document/subject *before* ranking."""
    embedder = get_embedder()
    qvec = embedder.encode_query(query)
    ranked = vectorstore.search(db, qvec, k, model=embedder.name, subject=subject, document_ids=document_ids)
    if not ranked:
        return []

    score_by_id = dict(ranked)
    chunks = (
        db.query(Chunk)
        .options(joinedload(Chunk.document))
        .filter(Chunk.id.in_(list(score_by_id)))
        .all()
    )
    hits = [
        SearchHit(
            chunk_id=c.id,
            document_id=c.document_id,
            document_title=c.document.title,
            subject=c.document.subject,
            color=c.document.color,
            page=c.page,
            heading=c.heading,
            text=c.text,
            score=round(score_by_id[c.id], 4),
        )
        for c in chunks
    ]
    hits.sort(key=lambda h: h.score, reverse=True)
    return hits
