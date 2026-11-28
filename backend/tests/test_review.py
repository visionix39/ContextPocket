"""Milestone 3: attempts, spaced repetition, weak-concept detection, the daily queue."""
from datetime import datetime, timedelta, timezone

from app.services.revision import AttemptLite as A
from app.services.revision import compute_mastery, quality_for, replay

from test_study import _upload

T0 = datetime(2026, 11, 10, 9, 0, tzinfo=timezone.utc)


def _days(n: float) -> datetime:
    return T0 + timedelta(days=n)


# --- pure engine -------------------------------------------------------------


def test_quality_mapping_uses_confidence():
    assert quality_for("correct", 3) == 5
    assert quality_for("correct", None) == 4  # unknown confidence counts as "fairly sure"
    assert quality_for("correct", 1) == 3  # a lucky guess barely passes
    assert quality_for("partial", 2) == 2  # partial never passes
    assert quality_for("missed", 3) == 0  # certain and wrong is the worst outcome
    assert quality_for("missed", 1) == 1


def test_sm2_intervals_grow_then_reset_on_lapse():
    st = replay([A("correct", 2, at=_days(0))])
    assert st.repetitions == 1 and st.interval_days == 1 and st.due_at == _days(1)
    assert st.status == "shaky" and "once" in st.reason

    st = replay([A("correct", 2, at=_days(0)), A("correct", 2, at=_days(1))])
    assert st.interval_days == 3 and st.due_at == _days(4)
    assert st.status == "solid"

    st = replay([A("correct", 2, at=_days(0)), A("correct", 2, at=_days(1)), A("correct", 3, at=_days(4))])
    assert st.interval_days >= 7  # 3 * ease(~2.6)
    assert st.status == "solid"  # not mastered yet: needs 4 in a row and a 2-week gap

    four = [A("correct", 3, at=_days(d)) for d in (0, 1, 4, 12)]
    st = replay(four)
    assert st.status == "mastered" and st.interval_days >= 14

    # a miss after learning resets the interval, counts a lapse and lowers ease
    lapsed = replay(four + [A("missed", 2, at=_days(30))])
    assert lapsed.repetitions == 0 and lapsed.interval_days == 0 and lapsed.due_at == _days(30)
    assert lapsed.lapses == 1
    assert lapsed.ease < st.ease
    assert lapsed.status == "shaky" and "Missed it last time" in lapsed.reason


def test_ease_has_a_floor():
    st = replay([A("missed", 3, at=_days(i)) for i in range(10)])
    assert st.ease == 1.3


def test_overconfident_miss_is_weak_immediately():
    st = replay([A("correct", 2, at=_days(0)), A("correct", 2, at=_days(1)), A("missed", 3, at=_days(4))])
    assert st.status == "weak"
    assert "certain" in st.reason
    assert st.overconfident == 1


def test_repeated_misses_are_weak_and_difficulty_weights_mastery():
    st = replay([A("correct", 2, at=_days(0)), A("missed", 2, at=_days(1)), A("missed", 2, at=_days(2))])
    assert st.status == "weak" and "Missed 2 of your last 3" in st.reason

    # same verdicts, but missing an *easy* question drags mastery down more than missing a hard one
    easy_miss = compute_mastery([A("correct", 2, difficulty=2), A("missed", 2, difficulty=1)])
    hard_miss = compute_mastery([A("correct", 2, difficulty=2), A("missed", 2, difficulty=3)])
    assert easy_miss < hard_miss

    # recency: the latest attempt counts more than any earlier one
    recovering = compute_mastery([A("missed", 2), A("correct", 2)])
    slipping = compute_mastery([A("correct", 2), A("missed", 2)])
    assert recovering > 0.5 > slipping
    # ...but one slip after a long run of right answers does not wipe out the history
    assert compute_mastery([A("correct", 2)] * 4 + [A("missed", 2)]) > 0.5


def test_new_concept_state():
    st = replay([])
    assert st.status == "new" and st.attempts == 0 and st.due_at is None


# --- API ---------------------------------------------------------------------


def _make_set(client, count=9):
    _upload(client)
    s = client.post("/study/sets", json={"count": count, "subject": "Deep Learning"}).json()
    return s["questions"]


def _by_kind(questions, kind):
    return [q for q in questions if q["kind"] == kind]


def test_record_attempts_and_concept_states(client):
    qs = _make_set(client)
    mcq = _by_kind(qs, "mcq")[0]
    fc = _by_kind(qs, "flashcard")[0]
    short = _by_kind(qs, "short")[0]

    # MCQ: graded server-side from the chosen option
    r = client.post("/review/attempts", json={"question_id": mcq["id"], "answer": mcq["answer"], "confidence": 3})
    assert r.status_code == 201, r.text
    a = r.json()
    assert a["verdict"] == "correct" and a["score"] == 1.0 and a["kind"] == "mcq"
    assert a["previous_status"] == "new"
    assert a["concept"]["concept"] == mcq["concept"] and a["concept"]["subject"] == "Deep Learning"
    assert a["concept"]["status"] == "shaky" and a["concept"]["attempts"] == 1 and a["concept"]["streak"] == 1
    assert a["schedule"]["quality"] == 5 and a["schedule"]["interval_days"] == 1
    assert "tomorrow" in a["schedule"]["explanation"]
    assert a["concept"]["due_at"].endswith("Z")

    # wrong MCQ option
    wrong = next(o for o in mcq["options"] if o != mcq["answer"])
    a2 = client.post("/review/attempts", json={"question_id": mcq["id"], "answer": wrong, "confidence": 1}).json()
    assert a2["verdict"] == "missed" and a2["previous_status"] == "shaky"
    assert a2["concept"]["attempts"] == 2 and a2["concept"]["recent"] == ["correct", "missed"]
    assert a2["schedule"]["interval_days"] == 0 and "today" in a2["schedule"]["explanation"]

    # flashcards are self-rated; verdict is required
    r = client.post("/review/attempts", json={"question_id": fc["id"]})
    assert r.status_code == 422
    a3 = client.post("/review/attempts", json={"question_id": fc["id"], "verdict": "correct", "confidence": 2}).json()
    assert a3["verdict"] == "correct" and a3["similarity"] is None

    # short answers go through the explainable grader
    a4 = client.post("/review/attempts", json={"question_id": short["id"], "answer": short["answer"], "confidence": 2}).json()
    assert a4["verdict"] == "correct" and a4["coverage"] is not None and a4["missing_terms"] == []

    # missing question
    assert client.post("/review/attempts", json={"question_id": 99999, "answer": "x"}).status_code == 404

    # concept list reflects everything above
    concepts = client.get("/review/concepts?subject=Deep%20Learning").json()
    names = {c["concept"]: c for c in concepts}
    assert mcq["concept"] in names and names[mcq["concept"]]["missed"] == 1
    assert all(c["question_count"] >= 1 for c in concepts)
    assert client.get("/review/concepts?status=weak").status_code == 200

    health = client.get("/health").json()
    assert health["attempts"] == 4


def test_queue_prioritises_weak_then_due_then_new(client):
    qs = _make_set(client)
    # pick three different concepts
    seen: dict[str, dict] = {}
    for q in qs:
        seen.setdefault(q["concept"], q)
    concepts = list(seen.values())
    assert len(concepts) >= 3
    weak_q, due_q, *_ = concepts

    def answer(q, correct: bool, confidence: int):
        if q["kind"] == "flashcard":
            body = {"question_id": q["id"], "verdict": "correct" if correct else "missed", "confidence": confidence}
        elif q["kind"] == "mcq":
            ans = q["answer"] if correct else next(o for o in q["options"] if o != q["answer"])
            body = {"question_id": q["id"], "answer": ans, "confidence": confidence}
        else:
            body = {"question_id": q["id"], "answer": q["answer"] if correct else "completely unrelated words", "confidence": confidence}
        r = client.post("/review/attempts", json=body)
        assert r.status_code == 201, r.text
        return r.json()

    # weak: certain but wrong
    w = answer(weak_q, correct=False, confidence=3)
    assert w["concept"]["status"] == "weak"
    # due today: a miss while unsure resets to "due now" (but isn't weak after one try)
    d = answer(due_q, correct=False, confidence=2)
    assert d["concept"]["status"] == "shaky" and d["schedule"]["interval_days"] == 0

    queue = client.get("/review/queue?subject=Deep%20Learning&limit=20").json()
    assert queue["weak"] == 1 and queue["due"] == 1
    assert queue["new"] == len(concepts) - 2
    assert queue["total_concepts"] == len(concepts)
    buckets = [i["bucket"] for i in queue["items"]]
    assert buckets[0] == "weak" and buckets[1] == "due"
    assert set(buckets[2:]) == {"new"}
    assert queue["items"][0]["question"]["concept"] == weak_q["concept"]
    assert queue["items"][0]["reason"].startswith("Weak:")
    assert queue["items"][1]["reason"].startswith("Review due today")
    assert queue["items"][2]["concept"] is None and "New concept" in queue["items"][2]["reason"]
    # one question per concept
    assert len({i["question"]["concept"] for i in queue["items"]}) == len(queue["items"])

    # a concept answered correctly is scheduled for tomorrow and only appears as "ahead" filler
    ok_q = concepts[2]
    answer(ok_q, correct=True, confidence=3)
    queue = client.get("/review/queue?subject=Deep%20Learning&limit=50").json()
    ahead = [i for i in queue["items"] if i["bucket"] == "ahead"]
    assert len(ahead) == 1 and ahead[0]["question"]["concept"] == ok_q["concept"]
    assert queue["next_due_at"] is not None
    # with a small limit the filler is left out
    small = client.get("/review/queue?subject=Deep%20Learning&limit=2").json()
    assert [i["bucket"] for i in small["items"]] == ["weak", "due"]

    stats = client.get("/review/stats?subject=Deep%20Learning").json()
    assert stats["today_attempts"] == 3 and stats["today_correct"] == 1
    assert stats["streak_days"] == 1
    assert stats["by_status"]["weak"] == 1 and stats["by_status"]["shaky"] >= 1
    assert stats["weak"] == 1 and stats["due"] == 1 and len(stats["days"]) == 14
    assert 0 < stats["accuracy_7d"] < 1

    health = client.get("/health").json()
    assert health["weak_concepts"] == 1 and health["due_today"] == 1


def test_queue_on_empty_library(client):
    queue = client.get("/review/queue").json()
    assert queue["items"] == [] and queue["total_concepts"] == 0 and queue["next_due_at"] is None
    stats = client.get("/review/stats").json()
    assert stats["today_attempts"] == 0 and stats["streak_days"] == 0 and stats["accuracy_7d"] is None


def test_deleting_questions_replays_concept_states(client):
    qs = _make_set(client)
    q = qs[0]
    body = {"question_id": q["id"], "verdict": "missed", "confidence": 3} if q["kind"] == "flashcard" else {
        "question_id": q["id"], "answer": "nonsense", "confidence": 3,
    }
    assert client.post("/review/attempts", json=body).status_code == 201
    assert client.get("/review/concepts").json()[0]["attempts"] == 1

    assert client.delete(f"/study/sets/{q['set_id']}").status_code == 204
    # attempts cascaded away, so the state has nothing left to replay and is dropped
    assert client.get("/review/concepts").json() == []
    assert client.get("/health").json()["attempts"] == 0
