"""Milestone 3 routes: record attempts, serve the daily queue, explain concepts."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from ..db import get_db
from ..models import Attempt, ConceptState, Document, Question
from ..schemas import (
    AttemptOut,
    AttemptRequest,
    ConceptStateOut,
    QueueItemOut,
    QueueOut,
    ReviewStatsOut,
    ScheduleOut,
)
from ..services.grading import grade
from ..services.ingest import pick_color
from ..services.revision import (
    build_queue,
    concept_key,
    quality_for,
    record_attempt,
    schedule_explanation,
    stats,
)
from .study import _question_out

router = APIRouter(prefix="/review", tags=["review"])


def _recent(db: Session, state_ids: list[int]) -> dict[int, list[str]]:
    if not state_ids:
        return {}
    rows = (
        db.query(Attempt.concept_id, Attempt.verdict)
        .filter(Attempt.concept_id.in_(state_ids))
        .order_by(Attempt.concept_id, Attempt.created_at, Attempt.id)
        .all()
    )
    out: dict[int, list[str]] = {}
    for cid, v in rows:
        out.setdefault(cid, []).append(v)
    return {cid: vs[-6:] for cid, vs in out.items()}


def _question_counts(db: Session, states: list[ConceptState]) -> dict[int, int]:
    """How many questions exist for each concept (by subject + normalised concept)."""
    if not states:
        return {}
    rows = (
        db.query(Document.subject, Question.concept, func.count(Question.id))
        .join(Document, Question.document_id == Document.id)
        .group_by(Document.subject, Question.concept)
        .all()
    )
    by_key: dict[tuple[str, str], int] = {}
    for subject, concept, n in rows:
        k = (subject, concept_key(concept or "Untitled"))
        by_key[k] = by_key.get(k, 0) + int(n)
    return {s.id: by_key.get((s.subject, s.concept_key), 0) for s in states}


def _state_out(s: ConceptState, recent: list[str] | None = None, question_count: int = 0) -> ConceptStateOut:
    return ConceptStateOut(
        id=s.id, subject=s.subject, concept=s.concept, status=s.status, reason=s.reason, mastery=s.mastery,
        attempts=s.attempts, correct=s.correct, partial=s.partial, missed=s.missed, streak=s.streak,
        lapses=s.lapses, overconfident=s.overconfident, ease=round(s.ease, 3), interval_days=s.interval_days,
        repetitions=s.repetitions, due_at=s.due_at, last_reviewed_at=s.last_reviewed_at,
        recent=recent or [], question_count=question_count, color=pick_color(s.subject),
    )


@router.post("/attempts", response_model=AttemptOut, status_code=201)
def create_attempt(body: AttemptRequest, db: Session = Depends(get_db)):
    q = (
        db.query(Question)
        .options(joinedload(Question.document), joinedload(Question.chunk))
        .filter(Question.id == body.question_id)
        .first()
    )
    if not q:
        raise HTTPException(404, "Question not found")

    detail: dict = {}
    if q.kind == "flashcard":
        if body.verdict is None:
            raise HTTPException(422, "Flashcards are self-rated: send verdict 'correct' or 'missed'")
        verdict = body.verdict
        score = {"correct": 1.0, "partial": 0.5, "missed": 0.0}[verdict]
        detail = dict(similarity=None, coverage=None, missing_terms=[])
    else:
        if body.answer is None:
            raise HTTPException(422, "Send the student's answer so it can be graded")
        g = grade(q, body.answer)
        verdict, score = g["verdict"], float(g["score"])
        detail = dict(similarity=g.get("similarity"), coverage=g.get("coverage"), missing_terms=g.get("missing_terms", []))

    # status before this attempt, so the UI can celebrate (or flag) a change
    prev_row = (
        db.query(ConceptState.status)
        .filter(ConceptState.subject == (q.document.subject if q.document else "General"),
                ConceptState.concept_key == concept_key(q.concept or "Untitled"))
        .first()
    )
    previous_status = prev_row[0] if prev_row else "new"

    attempt, row, st = record_attempt(
        db, q, verdict=verdict, score=score, confidence=body.confidence, answer=body.answer, time_ms=body.time_ms
    )
    recent = _recent(db, [row.id]).get(row.id, [])
    return AttemptOut(
        attempt_id=attempt.id, question_id=q.id, kind=q.kind, verdict=verdict, score=round(score, 3),
        confidence=body.confidence, reference=q.answer, explanation=q.explanation, **detail,
        concept=_state_out(row, recent, _question_counts(db, [row]).get(row.id, 0)),
        previous_status=previous_status,
        schedule=ScheduleOut(
            quality=quality_for(verdict, body.confidence), interval_days=st.interval_days, due_at=st.due_at,
            ease=round(st.ease, 3), explanation=schedule_explanation(st, verdict, body.confidence),
        ),
    )


@router.get("/queue", response_model=QueueOut)
def get_queue(
    subject: str | None = None,
    limit: int = Query(default=12, ge=1, le=50),
    db: Session = Depends(get_db),
):
    items, summary = build_queue(db, subject=subject, limit=limit)
    state_ids = [i.state.id for i in items if i.state]
    recent = _recent(db, state_ids)
    qcounts = _question_counts(db, [i.state for i in items if i.state])
    return QueueOut(
        subject=subject,
        items=[
            QueueItemOut(
                question=_question_out(i.question), bucket=i.bucket, reason=i.reason,
                concept=_state_out(i.state, recent.get(i.state.id, []), qcounts.get(i.state.id, 0)) if i.state else None,
            )
            for i in items
        ],
        **summary,
    )


@router.get("/concepts", response_model=list[ConceptStateOut])
def list_concepts(subject: str | None = None, status: str | None = None, db: Session = Depends(get_db)):
    q = db.query(ConceptState)
    if subject:
        q = q.filter(ConceptState.subject == subject)
    if status:
        q = q.filter(ConceptState.status == status)
    states = q.order_by(ConceptState.mastery.asc(), ConceptState.concept.asc()).all()
    recent = _recent(db, [s.id for s in states])
    qcounts = _question_counts(db, states)
    return [_state_out(s, recent.get(s.id, []), qcounts.get(s.id, 0)) for s in states]


@router.get("/stats", response_model=ReviewStatsOut)
def get_stats(subject: str | None = None, db: Session = Depends(get_db)):
    s = stats(db, subject=subject)
    _, summary = build_queue(db, subject=subject, limit=1)
    return ReviewStatsOut(
        subject=subject, **s,
        due=summary["due"], weak=summary["weak"], new=summary["new"], total_concepts=summary["total_concepts"],
    )
