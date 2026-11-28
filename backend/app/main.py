from __future__ import annotations

import logging
import threading
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func
from sqlalchemy.orm import Session

from .config import get_settings
from .db import engine, get_db, init_db
from .models import Attempt, Chunk, ConceptState, Document, Question, QuestionSet, utcnow
from .routers import documents, eval as eval_router, graph, review, search, study
from .schemas import HealthOut
from .services.embeddings import get_embedder
from .services import vectorstore
from .services.llm import LLMClient

log = logging.getLogger("contextpocket")


def _warm_up() -> None:
    try:
        emb = get_embedder()
        log.info("Embedding model ready: %s (dim=%d)", emb.name, emb.dim)
    except Exception:  # pragma: no cover
        log.exception("Failed to warm up embedding model")


def start_warm_up() -> None:
    """Load the embedding model in the background so the API answers immediately."""
    threading.Thread(target=_warm_up, daemon=True).start()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    start_warm_up()
    yield


settings = get_settings()
app = FastAPI(title=f"{settings.app_name} API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(documents.router)
app.include_router(search.router)
app.include_router(study.router)
app.include_router(review.router)
app.include_router(graph.router)
app.include_router(eval_router.router)


@app.get("/health", response_model=HealthOut)
def health(db: Session = Depends(get_db)):
    try:
        emb = get_embedder()
        dim: int | None = emb.dim
        name = emb.name
        index_size = vectorstore.count_indexed(db, model=name)
    except Exception:  # model still loading / failed
        dim, name, index_size = None, settings.resolved_embedding_model, 0
    llm = LLMClient()
    return HealthOut(
        status="ok",
        embedding_backend=settings.embedding_backend,
        embedding_model=name,
        embedding_dim=dim,
        database=engine.dialect.name,
        llm_available=llm.is_available(),
        llm_model=llm.model,
        llm_provider=llm.provider,
        documents=db.query(func.count(Document.id)).scalar() or 0,
        chunks=db.query(func.count(Chunk.id)).scalar() or 0,
        index_size=index_size,
        question_sets=db.query(func.count(QuestionSet.id)).scalar() or 0,
        questions=db.query(func.count(Question.id)).scalar() or 0,
        attempts=db.query(func.count(Attempt.id)).scalar() or 0,
        due_today=db.query(func.count(ConceptState.id))
        .filter(ConceptState.due_at <= utcnow(), ConceptState.status != "weak")
        .scalar()
        or 0,
        weak_concepts=db.query(func.count(ConceptState.id)).filter(ConceptState.status == "weak").scalar() or 0,
    )
