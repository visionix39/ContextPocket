"""Milestone 3: the adaptive revision engine.

Design goals, in order:

1. **Transparent.** Every number the UI shows (mastery, status, next review)
   comes from a small pure function over the student's own attempts, and each
   one carries a plain-English ``reason``.  Nothing is a black box.
2. **Rebuildable.** A :class:`ConceptState` is *always* the result of
   :func:`replay` over that concept's attempts in order.  Recording an attempt
   appends a row and replays; deleting questions deletes attempts and replays.
3. **Signals, not just accuracy.** Weak-concept detection looks at repeated
   attempts, the student's *confidence* (being certain and wrong is the
   strongest warning sign) and the question's *difficulty* (missing an easy
   question matters more than missing a hard one).

Scheduling is SM-2 (the algorithm behind Anki) with a quality score derived
from verdict x confidence.  Intervals: 1 day, 3 days, then interval x ease.
A miss or partial answer resets the concept to "due now".
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from ..models import Attempt, ConceptState, Document, Question, utcnow
from .questions import _norm

Verdict = str  # "correct" | "partial" | "missed"

STATUS_ORDER = ["weak", "shaky", "new", "solid", "mastered"]

# ---------------------------------------------------------------------------
# quality: verdict x confidence -> SM-2 quality (0..5)
# ---------------------------------------------------------------------------

#: confidence: 1 = guessing, 2 = fairly sure, 3 = certain, None = not asked (treated as 2)
_QUALITY: dict[tuple[str, int], int] = {
    ("correct", 3): 5,  # knew it cold
    ("correct", 2): 4,  # correct, some hesitation
    ("correct", 1): 3,  # lucky guess: counts, but barely
    ("partial", 3): 2,  # thought they knew it, only half right
    ("partial", 2): 2,
    ("partial", 1): 2,
    ("missed", 3): 0,  # certain and wrong: the strongest signal there is
    ("missed", 2): 1,
    ("missed", 1): 1,
}


def quality_for(verdict: Verdict, confidence: int | None) -> int:
    conf = confidence if confidence in (1, 2, 3) else 2
    return _QUALITY[(verdict, conf)]


def value_for(verdict: Verdict, score: float | None) -> float:
    """How much credit an attempt earns towards mastery (0..1)."""
    if verdict == "correct":
        return 1.0
    if verdict == "partial":
        return max(0.35, min(0.65, score if score is not None else 0.5))
    return 0.0


# ---------------------------------------------------------------------------
# replay: attempts -> state
# ---------------------------------------------------------------------------


@dataclass
class AttemptLite:
    """The few fields of an attempt the engine needs (lets tests avoid the DB)."""

    verdict: Verdict
    confidence: int | None = None
    difficulty: int = 2
    score: float | None = None
    at: datetime = field(default_factory=utcnow)


@dataclass
class State:
    attempts: int = 0
    correct: int = 0
    partial: int = 0
    missed: int = 0
    streak: int = 0
    lapses: int = 0
    overconfident: int = 0
    ease: float = 2.5
    interval_days: float = 0.0
    repetitions: int = 0
    due_at: datetime | None = None
    last_reviewed_at: datetime | None = None
    mastery: float = 0.0
    status: str = "new"
    reason: str = "Not practised yet"
    last_quality: int | None = None
    recent: list[str] = field(default_factory=list)  # last verdicts, oldest first


def _sm2_step(st: State, q: int, at: datetime) -> None:
    if q >= 3:
        if st.repetitions == 0:
            st.interval_days = 1.0
        elif st.repetitions == 1:
            st.interval_days = 3.0
        else:
            st.interval_days = float(round(st.interval_days * st.ease))
        st.repetitions += 1
        st.due_at = at + timedelta(days=st.interval_days)
    else:
        if st.repetitions > 0:
            st.lapses += 1
        st.repetitions = 0
        st.interval_days = 0.0
        st.due_at = at  # due again now
    st.ease = max(1.3, st.ease + 0.1 - (5 - q) * (0.08 + (5 - q) * 0.02))


# recency decay per step back in time and how much difficulty skews an attempt's weight
_DECAY = 0.65  # each older attempt counts about two-thirds of the one after it
_MAX_HISTORY = 8
_DIFFICULTY_WEIGHT_CORRECT = {1: 0.8, 2: 1.0, 3: 1.25}  # a hard question right is strong evidence
_DIFFICULTY_WEIGHT_WRONG = {1: 1.25, 2: 1.0, 3: 0.8}  # an easy question wrong is strong evidence


def compute_mastery(history: list[AttemptLite]) -> float:
    """Recency- and difficulty-weighted average of recent attempt values."""
    recent = history[-_MAX_HISTORY:]
    if not recent:
        return 0.0
    num = den = 0.0
    for i, a in enumerate(reversed(recent)):  # i = 0 is the latest
        w_rec = _DECAY**i
        v = value_for(a.verdict, a.score)
        table = _DIFFICULTY_WEIGHT_CORRECT if v >= 0.5 else _DIFFICULTY_WEIGHT_WRONG
        w = w_rec * table.get(a.difficulty, 1.0)
        num += w * v
        den += w
    return round(num / den, 4) if den else 0.0


def classify(st: State, history: list[AttemptLite]) -> tuple[str, str]:
    """Return (status, reason). Order of checks matters: strongest signals first."""
    n = st.attempts
    if n == 0:
        return "new", "Not practised yet"
    last = history[-1]
    recent = history[-3:]
    recent_missed = sum(1 for a in recent if a.verdict == "missed")
    recent_partial = sum(1 for a in recent if a.verdict == "partial")

    # weak: confidence + repetition signals
    if last.verdict == "missed" and last.confidence == 3:
        return "weak", "You were certain but missed it last time"
    if n >= 2 and recent_missed >= 2:
        return "weak", f"Missed {recent_missed} of your last {len(recent)}"
    if n >= 2 and st.mastery < 0.5:
        return "weak", "Under half right recently"
    if st.lapses >= 2 and st.mastery < 0.75:
        return "weak", f"Forgotten {st.lapses} times after learning it"
    if last.verdict == "missed" and last.difficulty == 1:
        return "weak", "Missed an easy question last time"

    # mastered / solid: steady correct answers with a growing interval
    if st.streak >= 4 and st.mastery >= 0.9 and st.interval_days >= 14:
        return "mastered", f"Right {st.streak} in a row, next review in {int(st.interval_days)} days"
    if st.streak >= 2 and st.mastery >= 0.75:
        return "solid", f"Right {st.streak} in a row"

    # everything else is shaky, with the most useful hint
    if last.verdict == "missed":
        return "shaky", "Missed it last time"
    if last.verdict == "partial" or recent_partial:
        return "shaky", "Only partly right recently"
    if n == 1:
        return "shaky", "Right once, needs a repeat to stick"
    return "shaky", "Mixed results so far"


def replay(history: list[AttemptLite]) -> State:
    st = State()
    for a in history:
        st.attempts += 1
        setattr(st, a.verdict, getattr(st, a.verdict) + 1)
        st.streak = st.streak + 1 if a.verdict == "correct" else 0
        q = quality_for(a.verdict, a.confidence)
        if a.verdict == "missed" and a.confidence == 3:
            st.overconfident += 1
        _sm2_step(st, q, a.at)
        st.last_reviewed_at = a.at
        st.last_quality = q
    st.mastery = compute_mastery(history)
    st.status, st.reason = classify(st, history)
    st.recent = [a.verdict for a in history[-6:]]
    return st


def schedule_explanation(st: State, verdict: Verdict, confidence: int | None) -> str:
    """One sentence saying why the next review is when it is."""
    conf = {1: "guessing", 2: "fairly sure", 3: "certain", None: "not sure"}.get(confidence, "not sure")
    if st.interval_days <= 0:
        return f"{'Partly right' if verdict == 'partial' else 'Missed'} while {conf}, so it comes back in today's queue."
    if st.repetitions == 1:
        return f"First time right ({conf}), so we check again tomorrow."
    if st.repetitions == 2:
        return f"Right twice, so the gap grows to {int(st.interval_days)} days."
    return (
        f"Right {st.repetitions} times; interval x{st.ease:.2f} ease = {int(st.interval_days)} days"
        f"{' (ease dropped because you were ' + conf + ')' if confidence == 1 else ''}."
    )


# ---------------------------------------------------------------------------
# persistence
# ---------------------------------------------------------------------------


def concept_key(concept: str) -> str:
    return _norm(concept)[:200] or "untitled"


def get_or_create_state(db: Session, *, subject: str, concept: str) -> ConceptState:
    key = concept_key(concept)
    st = db.query(ConceptState).filter(ConceptState.subject == subject, ConceptState.concept_key == key).first()
    if st is None:
        st = ConceptState(subject=subject, concept=concept.strip() or "Untitled", concept_key=key)
        db.add(st)
        db.flush()
    return st


def _lite(a: Attempt) -> AttemptLite:
    return AttemptLite(verdict=a.verdict, confidence=a.confidence, difficulty=a.difficulty, score=a.score, at=_aware(a.created_at))


def _aware(dt: datetime | None) -> datetime:
    if dt is None:
        return utcnow()
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def apply_state(row: ConceptState, st: State) -> None:
    for f in ("attempts", "correct", "partial", "missed", "streak", "lapses", "overconfident", "ease",
              "interval_days", "repetitions", "due_at", "last_reviewed_at", "mastery", "status", "reason"):
        setattr(row, f, getattr(st, f))


def rebuild_state(db: Session, row: ConceptState) -> State:
    """Replay the concept's attempts into its row (used after deletes)."""
    attempts = db.query(Attempt).filter(Attempt.concept_id == row.id).order_by(Attempt.created_at, Attempt.id).all()
    st = replay([_lite(a) for a in attempts])
    apply_state(row, st)
    return st


def record_attempt(
    db: Session,
    question: Question,
    *,
    verdict: Verdict,
    score: float,
    confidence: int | None,
    answer: str | None,
    time_ms: int | None,
) -> tuple[Attempt, ConceptState, State]:
    subject = question.document.subject if question.document else "General"
    row = get_or_create_state(db, subject=subject, concept=question.concept or "Untitled")
    a = Attempt(
        question_id=question.id, concept_id=row.id, kind=question.kind, difficulty=question.difficulty,
        verdict=verdict, score=score, confidence=confidence, quality=quality_for(verdict, confidence),
        answer=answer, time_ms=time_ms,
    )
    db.add(a)
    db.flush()
    st = rebuild_state(db, row)
    db.commit()
    return a, row, st


def rebuild_all(db: Session) -> int:
    """Replay every concept; drop states that no longer have attempts."""
    n = 0
    for row in db.query(ConceptState).all():
        st = rebuild_state(db, row)
        if st.attempts == 0:
            db.delete(row)
        n += 1
    db.commit()
    return n


# ---------------------------------------------------------------------------
# the daily queue
# ---------------------------------------------------------------------------


@dataclass
class QueueItem:
    question: Question
    state: ConceptState | None
    bucket: str  # weak | due | new | ahead
    reason: str


def _subject_of(q: Question) -> str:
    return q.document.subject if q.document else "General"


def _pick_question(cands: list[Question], attempts_per_q: dict[int, int], prefer_hard: bool) -> Question:
    """Least-practised question for the concept; for weak concepts prefer the harder kinds."""
    kind_rank = {"short": 0, "mcq": 1, "flashcard": 2} if prefer_hard else {"flashcard": 0, "mcq": 1, "short": 2}
    return min(cands, key=lambda q: (attempts_per_q.get(q.id, 0), kind_rank.get(q.kind, 3), q.id))


def _humanize_due(due: datetime, now: datetime) -> str:
    days = (now - due).total_seconds() / 86400
    if days < 0:
        ahead = -days
        return "due later today" if ahead < 1 else f"due in {math.ceil(ahead)} day{'s' if ahead >= 2 else ''}"
    if days < 1:
        return "due today"
    d = int(days)
    return f"{d} day{'s' if d > 1 else ''} overdue"


def build_queue(db: Session, *, subject: str | None, limit: int = 12, now: datetime | None = None) -> tuple[list[QueueItem], dict]:
    now = now or utcnow()
    qs = (
        db.query(Question)
        .options(joinedload(Question.document), joinedload(Question.chunk))
        .join(Document, Question.document_id == Document.id)
        .filter(or_(Question.support.is_(None), Question.support != "unsupported"))  # M4: keep flagged items out
    )
    if subject:
        qs = qs.filter(Document.subject == subject)
    questions = qs.all()

    states_q = db.query(ConceptState)
    if subject:
        states_q = states_q.filter(ConceptState.subject == subject)
    states = {(s.subject, s.concept_key): s for s in states_q.all()}

    counts = dict(db.query(Attempt.question_id, func.count(Attempt.id)).group_by(Attempt.question_id).all())

    by_concept: dict[tuple[str, str], list[Question]] = {}
    for q in questions:
        by_concept.setdefault((_subject_of(q), concept_key(q.concept or "Untitled")), []).append(q)

    weak: list[QueueItem] = []
    due: list[QueueItem] = []
    new: list[QueueItem] = []
    ahead: list[QueueItem] = []
    for key, cands in by_concept.items():
        st = states.get(key)
        if st is None or st.attempts == 0:
            q = _pick_question(cands, counts, prefer_hard=False)
            new.append(QueueItem(q, None, "new", "New concept, not practised yet"))
            continue
        st_due = _aware(st.due_at) if st.due_at else now
        is_due = st_due <= now
        if st.status == "weak":
            q = _pick_question(cands, counts, prefer_hard=True)
            weak.append(QueueItem(q, st, "weak", f"Weak: {st.reason.lower()}"))
        elif is_due:
            q = _pick_question(cands, counts, prefer_hard=False)
            due.append(QueueItem(q, st, "due", f"Review {_humanize_due(st_due, now)}: {st.reason.lower()}"))
        else:
            q = _pick_question(cands, counts, prefer_hard=False)
            ahead.append(QueueItem(q, st, "ahead", f"Ahead of schedule ({_humanize_due(st_due, now)})"))

    weak.sort(key=lambda i: (i.state.mastery if i.state else 0, i.question.id))
    due.sort(key=lambda i: (_aware(i.state.due_at) if i.state and i.state.due_at else now, i.question.id))
    new.sort(key=lambda i: i.question.id)
    ahead.sort(key=lambda i: (_aware(i.state.due_at) if i.state and i.state.due_at else now, i.question.id))

    items = (weak + due + new)[:limit]
    if len(items) < limit:
        items += ahead[: limit - len(items)]

    next_due = min((_aware(i.state.due_at) for i in ahead if i.state and i.state.due_at), default=None)
    summary = dict(
        weak=len(weak), due=len(due), new=len(new), ahead=len(ahead),
        total_concepts=len(by_concept), next_due_at=next_due,
    )
    return items, summary


# ---------------------------------------------------------------------------
# stats for the dashboard
# ---------------------------------------------------------------------------


def _day(dt: datetime) -> str:
    return _aware(dt).astimezone(timezone.utc).date().isoformat()


def stats(db: Session, *, subject: str | None, days: int = 14, now: datetime | None = None) -> dict:
    now = now or utcnow()
    aq = db.query(Attempt).options(joinedload(Attempt.concept_state))
    if subject:
        aq = aq.join(ConceptState, Attempt.concept_id == ConceptState.id).filter(ConceptState.subject == subject)
    since = now - timedelta(days=days + 1)
    attempts = aq.filter(Attempt.created_at >= since).order_by(Attempt.created_at).all()

    by_day: dict[str, dict[str, int]] = {}
    for i in range(days):
        d = (now - timedelta(days=days - 1 - i)).date().isoformat()
        by_day[d] = {"date": d, "attempts": 0, "correct": 0}
    for a in attempts:
        d = _day(a.created_at)
        if d in by_day:
            by_day[d]["attempts"] += 1
            if a.verdict == "correct":
                by_day[d]["correct"] += 1

    # streak: consecutive days (ending today or yesterday) with at least one attempt
    all_days = sorted({_day(a.created_at) for a in aq.all()}, reverse=True)
    streak = 0
    cursor = now.date()
    day_set = set(all_days)
    if cursor.isoformat() not in day_set:
        cursor -= timedelta(days=1)
    while cursor.isoformat() in day_set:
        streak += 1
        cursor -= timedelta(days=1)

    week = [a for a in attempts if _aware(a.created_at) >= now - timedelta(days=7)]
    acc7 = round(sum(value_for(a.verdict, a.score) for a in week) / len(week), 3) if week else None
    today = by_day[now.date().isoformat()]

    sq = db.query(ConceptState.status, func.count(ConceptState.id))
    if subject:
        sq = sq.filter(ConceptState.subject == subject)
    by_status = {k: 0 for k in STATUS_ORDER}
    for status, n in sq.group_by(ConceptState.status).all():
        by_status[status] = int(n)

    return dict(
        today_attempts=today["attempts"], today_correct=today["correct"], streak_days=streak,
        accuracy_7d=acc7, by_status=by_status, days=list(by_day.values()),
    )
