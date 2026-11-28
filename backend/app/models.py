"""SQLAlchemy models.

* Milestone 1: ``Document`` and ``Chunk`` (the knowledge library; a chunk carries its
  own embedding so the vector index is just the database).
* Milestone 2: ``QuestionSet`` and ``Question``.  Every question points at the
  exact chunk it was generated from, so the UI can always show the source and
  later milestones can roll accuracy up to concepts and documents.
* Milestone 4: ``Question.support`` (evidence-supports-answer verdict); the concept
  graph is derived from existing rows and needs no table.
* Milestone 3: ``Attempt`` (one row per answered card) and ``ConceptState`` (one
  row per subject + concept, recomputed by replaying its attempts so every
  number on the review page can be explained).
"""
from __future__ import annotations

from datetime import datetime, timezone

import json

from pgvector.sqlalchemy import Vector
from sqlalchemy import DateTime, Float, ForeignKey, Integer, LargeBinary, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# Chunk embeddings live next to the text they describe: raw float32 bytes in SQLite
# (searched with numpy), a pgvector ``vector`` in Postgres (searched in SQL).  The
# column is untyped on purpose so switching embedding model only needs a reindex.
EmbeddingType = LargeBinary().with_variant(Vector(), "postgresql")


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(300))
    filename: Mapped[str] = mapped_column(String(300))
    stored_path: Mapped[str] = mapped_column(String(500))
    file_type: Mapped[str] = mapped_column(String(20))  # pdf | md | txt
    subject: Mapped[str] = mapped_column(String(120), default="General")
    color: Mapped[str] = mapped_column(String(20), default="lavender")
    status: Mapped[str] = mapped_column(String(20), default="ready")  # processing|ready|failed
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    page_count: Mapped[int] = mapped_column(Integer, default=0)
    char_count: Mapped[int] = mapped_column(Integer, default=0)
    chunk_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    chunks: Mapped[list["Chunk"]] = relationship(
        back_populates="document", cascade="all, delete-orphan", order_by="Chunk.index"
    )


class Chunk(Base):
    __tablename__ = "chunks"

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    index: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    heading: Mapped[str | None] = mapped_column(String(300), nullable=True)
    char_count: Mapped[int] = mapped_column(Integer, default=0)
    # None until embedded; ``embedding_model`` records which model produced the vector so
    # stale vectors are ignored (never compared) after a model switch until a reindex.
    embedding: Mapped[object | None] = mapped_column(EmbeddingType, nullable=True)
    embedding_model: Mapped[str | None] = mapped_column(String(120), nullable=True)

    document: Mapped[Document] = relationship(back_populates="chunks")


class QuestionSet(Base):
    __tablename__ = "question_sets"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(300))
    subject: Mapped[str | None] = mapped_column(String(120), nullable=True)
    document_id: Mapped[int | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL"), nullable=True
    )
    topic: Mapped[str | None] = mapped_column(String(300), nullable=True)
    kinds: Mapped[str] = mapped_column(String(60), default="mcq,short,flashcard")  # comma separated
    generator: Mapped[str] = mapped_column(String(20), default="rules")  # llm | rules | mixed
    model: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    questions: Mapped[list["Question"]] = relationship(
        back_populates="set", cascade="all, delete-orphan", order_by="Question.id", passive_deletes=True
    )

    @property
    def kind_list(self) -> list[str]:
        return [k for k in self.kinds.split(",") if k]


class Question(Base):
    __tablename__ = "questions"

    id: Mapped[int] = mapped_column(primary_key=True)
    set_id: Mapped[int] = mapped_column(ForeignKey("question_sets.id", ondelete="CASCADE"), index=True)
    # Deleting a document deletes its chunks, which deletes the questions built on them.
    chunk_id: Mapped[int] = mapped_column(ForeignKey("chunks.id", ondelete="CASCADE"), index=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(20))  # mcq | short | flashcard
    prompt: Mapped[str] = mapped_column(Text)
    options_json: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON list for mcq
    answer: Mapped[str] = mapped_column(Text)
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    concept: Mapped[str] = mapped_column(String(200), default="")
    difficulty: Mapped[int] = mapped_column(Integer, default=2)  # 1 easy .. 3 hard
    evidence: Mapped[str] = mapped_column(Text, default="")  # verbatim span from the chunk
    generator: Mapped[str] = mapped_column(String(20), default="rules")  # llm | rules
    # Milestone 4: does the evidence actually support the answer? (None = not checked yet)
    support: Mapped[str | None] = mapped_column(String(12), nullable=True)  # supported | weak | unsupported
    support_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    set: Mapped[QuestionSet] = relationship(back_populates="questions")
    chunk: Mapped[Chunk] = relationship()
    document: Mapped[Document] = relationship()

    @property
    def options(self) -> list[str]:
        return json.loads(self.options_json) if self.options_json else []


class ConceptState(Base):
    """Where a student stands on one concept within one subject.

    Everything here is derived from the concept's ``Attempt`` rows by
    :func:`app.services.revision.replay`, so the row can always be rebuilt.
    """

    __tablename__ = "concept_states"
    __table_args__ = (UniqueConstraint("subject", "concept_key", name="uq_concept_subject_key"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    subject: Mapped[str] = mapped_column(String(120), index=True)
    concept: Mapped[str] = mapped_column(String(200))
    concept_key: Mapped[str] = mapped_column(String(200), index=True)

    attempts: Mapped[int] = mapped_column(Integer, default=0)
    correct: Mapped[int] = mapped_column(Integer, default=0)
    partial: Mapped[int] = mapped_column(Integer, default=0)
    missed: Mapped[int] = mapped_column(Integer, default=0)
    streak: Mapped[int] = mapped_column(Integer, default=0)  # consecutive correct
    lapses: Mapped[int] = mapped_column(Integer, default=0)  # times a learned concept was missed
    overconfident: Mapped[int] = mapped_column(Integer, default=0)  # "certain" but wrong

    # spaced repetition (SM-2 style)
    ease: Mapped[float] = mapped_column(Float, default=2.5)
    interval_days: Mapped[float] = mapped_column(Float, default=0.0)
    repetitions: Mapped[int] = mapped_column(Integer, default=0)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    mastery: Mapped[float] = mapped_column(Float, default=0.0)  # 0..1, recency + difficulty weighted
    status: Mapped[str] = mapped_column(String(12), default="new")  # new|weak|shaky|solid|mastered
    reason: Mapped[str] = mapped_column(String(200), default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    attempt_rows: Mapped[list["Attempt"]] = relationship(
        back_populates="concept_state", cascade="all, delete-orphan", order_by="Attempt.id", passive_deletes=True
    )


class Attempt(Base):
    __tablename__ = "attempts"

    id: Mapped[int] = mapped_column(primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"), index=True)
    concept_id: Mapped[int] = mapped_column(ForeignKey("concept_states.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(20))
    difficulty: Mapped[int] = mapped_column(Integer, default=2)
    verdict: Mapped[str] = mapped_column(String(10))  # correct | partial | missed
    score: Mapped[float] = mapped_column(Float, default=0.0)  # 0..1
    confidence: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 1 guessing, 2 fairly sure, 3 certain
    quality: Mapped[int] = mapped_column(Integer, default=0)  # SM-2 quality 0..5 derived from verdict x confidence
    answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    time_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)

    question: Mapped[Question] = relationship()
    concept_state: Mapped[ConceptState] = relationship(back_populates="attempt_rows")
