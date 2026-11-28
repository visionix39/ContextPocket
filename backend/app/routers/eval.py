"""Milestone 4: quality checks — question grounding and retrieval metrics."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from ..db import get_db
from ..models import Question
from ..schemas import FlaggedQuestion, RetrievalEvalOut, RetrievalEvalRequest, SupportSummary
from ..services.evaluation import DEFAULT_EVAL_PATH, evaluate_retrieval, load_eval_set
from ..services.support import assess_many

router = APIRouter(prefix="/eval", tags=["eval"])


def _recheck(db: Session, questions: list[Question]) -> int:
    if not questions:
        return 0
    results = assess_many([(q.answer, q.evidence, q.chunk.text if q.chunk else "") for q in questions])
    for q, s in zip(questions, results, strict=True):
        q.support, q.support_score = s.verdict, s.score
    db.commit()
    return len(questions)


def _summary(db: Session, rechecked: int) -> SupportSummary:
    counts = {k: 0 for k in ("supported", "weak", "unsupported")}
    unchecked = 0
    for verdict, n in db.query(Question.support, func.count(Question.id)).group_by(Question.support).all():
        if verdict in counts:
            counts[verdict] = int(n)
        else:
            unchecked += int(n)
    flagged_rows = (
        db.query(Question)
        .options(joinedload(Question.document), joinedload(Question.set))
        .filter(Question.support.in_(["weak", "unsupported"]))
        .order_by(Question.support_score.asc(), Question.id.asc())
        .limit(50)
        .all()
    )
    flagged = [
        FlaggedQuestion(
            id=q.id, set_id=q.set_id, set_title=q.set.title if q.set else "", kind=q.kind, prompt=q.prompt,
            answer=q.answer, evidence=q.evidence, concept=q.concept, generator=q.generator,
            support=q.support or "unsupported", support_score=q.support_score or 0.0,
            document_title=q.document.title if q.document else "",
        )
        for q in flagged_rows
    ]
    total = sum(counts.values()) + unchecked
    return SupportSummary(total=total, unchecked=unchecked, rechecked=rechecked, flagged=flagged, **counts)


@router.get("/support", response_model=SupportSummary)
def support_summary(db: Session = Depends(get_db)):
    """Grounding summary; questions never checked (older sets) are checked on the way."""
    pending = db.query(Question).options(joinedload(Question.chunk)).filter(Question.support.is_(None)).all()
    n = _recheck(db, pending)
    return _summary(db, n)


@router.post("/support", response_model=SupportSummary)
def support_recheck(db: Session = Depends(get_db)):
    """Re-run the evidence-supports-answer check over every question."""
    all_q = db.query(Question).options(joinedload(Question.chunk)).all()
    n = _recheck(db, all_q)
    return _summary(db, n)


@router.post("/retrieval", response_model=RetrievalEvalOut)
def retrieval_eval(body: RetrievalEvalRequest, db: Session = Depends(get_db)):
    if not DEFAULT_EVAL_PATH.exists():
        raise HTTPException(404, f"Evaluation set not found at {DEFAULT_EVAL_PATH}")
    items = load_eval_set()
    if body.ids:
        items = [i for i in items if i.id in set(body.ids)]
    if not items:
        raise HTTPException(422, "No evaluation items selected")
    result = evaluate_retrieval(db, items, k=body.k, subject=body.subject)
    return RetrievalEvalOut(eval_set=DEFAULT_EVAL_PATH.name, **result)
