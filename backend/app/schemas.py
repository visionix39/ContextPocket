from __future__ import annotations

from datetime import datetime, timezone

from typing import Literal

from pydantic import BaseModel, Field, field_serializer


def _utc_iso(value: datetime) -> str:
    # SQLite stores naive datetimes; we always write UTC, so label it as such.
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat().replace("+00:00", "Z")


class DocumentOut(BaseModel):
    id: int
    title: str
    filename: str
    file_type: str
    subject: str
    color: str
    status: str
    error: str | None = None
    page_count: int
    char_count: int
    chunk_count: int
    created_at: datetime

    model_config = {"from_attributes": True}

    @field_serializer("created_at")
    def _utc(self, value: datetime) -> str:
        return _utc_iso(value)


class DocumentUpdate(BaseModel):
    title: str | None = None
    subject: str | None = None
    color: str | None = None


class ChunkOut(BaseModel):
    id: int
    document_id: int
    index: int
    text: str
    page: int | None
    heading: str | None

    model_config = {"from_attributes": True}


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    k: int = Field(default=6, ge=1, le=50)
    document_ids: list[int] | None = None
    subject: str | None = None


class SearchHit(BaseModel):
    chunk_id: int
    document_id: int
    document_title: str
    subject: str
    color: str
    page: int | None
    heading: str | None
    text: str
    score: float


class SearchResponse(BaseModel):
    query: str
    hits: list[SearchHit]


class AskRequest(SearchRequest):
    k: int = Field(default=5, ge=1, le=12)


class AskResponse(BaseModel):
    query: str
    answer: str
    mode: str  # "llm" | "extractive"
    model: str | None
    sources: list[SearchHit]


class SubjectSummary(BaseModel):
    subject: str
    color: str
    document_count: int
    chunk_count: int


class HealthOut(BaseModel):
    status: str
    embedding_backend: str
    embedding_model: str
    embedding_dim: int | None
    database: str  # sqlite | postgresql
    llm_available: bool
    llm_model: str
    llm_provider: str  # ollama | <api host>
    documents: int
    chunks: int
    index_size: int
    question_sets: int
    questions: int
    attempts: int = 0
    due_today: int = 0
    weak_concepts: int = 0


# --- Milestone 2: quizzes & flashcards -------------------------------------

QuestionKind = Literal["mcq", "short", "flashcard"]


class GenerateRequest(BaseModel):
    kinds: list[QuestionKind] = Field(default=["mcq", "short", "flashcard"], min_length=1)
    count: int = Field(default=10, ge=1, le=40)
    subject: str | None = None
    document_ids: list[int] | None = None
    topic: str | None = Field(default=None, max_length=300)
    title: str | None = Field(default=None, max_length=300)


class SourceRef(BaseModel):
    document_id: int
    document_title: str
    subject: str
    color: str
    page: int | None
    heading: str | None


class QuestionOut(BaseModel):
    id: int
    set_id: int
    chunk_id: int
    kind: QuestionKind
    prompt: str
    options: list[str]
    answer: str
    explanation: str | None
    concept: str
    difficulty: int
    evidence: str
    generator: str
    support: str | None = None  # supported | weak | unsupported | None (unchecked)
    support_score: float | None = None
    source: SourceRef


class QuestionSetSummary(BaseModel):
    id: int
    title: str
    subject: str | None
    document_id: int | None
    topic: str | None
    kinds: list[str]
    generator: str
    model: str | None
    created_at: datetime
    question_count: int
    counts: dict[str, int]
    color: str

    @field_serializer("created_at")
    def _utc(self, value: datetime) -> str:
        return _utc_iso(value)


class QuestionSetOut(QuestionSetSummary):
    questions: list[QuestionOut]


class GradeRequest(BaseModel):
    question_id: int
    answer: str = Field(max_length=4000)


class GradeResponse(BaseModel):
    question_id: int
    verdict: Literal["correct", "partial", "missed"]
    score: float
    similarity: float
    coverage: float
    missing_terms: list[str]
    reference: str
    explanation: str | None


# --- Milestone 3: adaptive revision ----------------------------------------

Verdict = Literal["correct", "partial", "missed"]
ConceptStatus = Literal["new", "weak", "shaky", "solid", "mastered"]


class AttemptRequest(BaseModel):
    question_id: int
    answer: str | None = Field(default=None, max_length=4000)
    verdict: Verdict | None = None  # required for flashcards (self-rated); ignored otherwise
    confidence: Literal[1, 2, 3] | None = None  # 1 guessing, 2 fairly sure, 3 certain
    time_ms: int | None = Field(default=None, ge=0, le=3_600_000)


class ConceptStateOut(BaseModel):
    id: int
    subject: str
    concept: str
    status: ConceptStatus
    reason: str
    mastery: float
    attempts: int
    correct: int
    partial: int
    missed: int
    streak: int
    lapses: int
    overconfident: int
    ease: float
    interval_days: float
    repetitions: int
    due_at: datetime | None
    last_reviewed_at: datetime | None
    recent: list[Verdict] = []  # last verdicts, oldest first
    question_count: int = 0
    color: str = "lavender"

    @field_serializer("due_at", "last_reviewed_at")
    def _ser_dt(self, v: datetime | None) -> str | None:
        return _utc_iso(v) if v else None


class ScheduleOut(BaseModel):
    quality: int
    interval_days: float
    due_at: datetime | None
    ease: float
    explanation: str

    @field_serializer("due_at")
    def _ser_due(self, v: datetime | None) -> str | None:
        return _utc_iso(v) if v else None


class AttemptOut(BaseModel):
    attempt_id: int
    question_id: int
    kind: QuestionKind
    verdict: Verdict
    score: float
    confidence: int | None
    # grading detail (short answers; MCQ gets similarity/coverage of 1 or 0)
    similarity: float | None = None
    coverage: float | None = None
    missing_terms: list[str] = []
    reference: str
    explanation: str | None
    concept: ConceptStateOut
    previous_status: ConceptStatus
    schedule: ScheduleOut


class QueueItemOut(BaseModel):
    question: QuestionOut
    bucket: Literal["weak", "due", "new", "ahead"]
    reason: str
    concept: ConceptStateOut | None


class QueueOut(BaseModel):
    subject: str | None
    items: list[QueueItemOut]
    weak: int
    due: int
    new: int
    ahead: int
    total_concepts: int
    next_due_at: datetime | None

    @field_serializer("next_due_at")
    def _ser_next(self, v: datetime | None) -> str | None:
        return _utc_iso(v) if v else None


class DayStat(BaseModel):
    date: str
    attempts: int
    correct: int


class ReviewStatsOut(BaseModel):
    subject: str | None
    today_attempts: int
    today_correct: int
    streak_days: int
    accuracy_7d: float | None
    by_status: dict[str, int]
    days: list[DayStat]
    due: int
    weak: int
    new: int
    total_concepts: int


# --- Milestone 4: concept graph & evaluation ---------------------------------


class GraphNode(BaseModel):
    id: str
    concept: str
    subject: str
    color: str
    question_count: int
    kinds: dict[str, int]
    document_ids: list[int]
    documents: list[dict]
    evidence: str
    status: ConceptStatus
    mastery: float
    reason: str
    attempts: int
    due_at: datetime | None
    degree: int

    @field_serializer("due_at")
    def _ser_due(self, v: datetime | None) -> str | None:
        return _utc_iso(v) if v else None


class GraphEdge(BaseModel):
    source: str
    target: str
    weight: float
    kinds: list[str]


class GraphOut(BaseModel):
    subject: str | None
    nodes: list[GraphNode]
    edges: list[GraphEdge]


class FlaggedQuestion(BaseModel):
    id: int
    set_id: int
    set_title: str
    kind: QuestionKind
    prompt: str
    answer: str
    evidence: str
    concept: str
    generator: str
    support: str
    support_score: float
    document_title: str


class SupportSummary(BaseModel):
    total: int
    supported: int
    weak: int
    unsupported: int
    unchecked: int
    rechecked: int
    flagged: list[FlaggedQuestion]


class RetrievalEvalRequest(BaseModel):
    k: int = Field(default=5, ge=1, le=20)
    subject: str | None = None
    ids: list[str] | None = None


class RetrievalItemResult(BaseModel):
    id: str
    question: str
    expect_phrase: str
    rank: int | None
    relevant: bool
    top: list[dict]


class RetrievalEvalOut(BaseModel):
    eval_set: str
    n: int
    k: int
    hit_at_1: float | None
    hit_at_3: float | None
    hit_at_k: float | None
    mrr: float | None
    items: list[RetrievalItemResult]
