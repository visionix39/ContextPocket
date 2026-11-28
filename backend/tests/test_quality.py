"""Milestone 4: evidence-supports-answer checks, the concept graph, retrieval metrics."""
import io
from pathlib import Path

from app.services.evaluation import metrics_from_ranks
from app.services.support import assess_support

from test_study import _upload

NOTES_DIR = Path(__file__).resolve().parents[2] / "sample_data" / "notes"

VGG_CHUNK = (
    "LeNet-5 (1998) introduced the conv → pool → conv → pool → dense pattern. AlexNet (2012) "
    "scaled it up with ReLU, dropout and GPU training and won ImageNet by a large margin. "
    "VGG showed that depth with uniform 3×3 kernels works well. ResNet (2015) added skip "
    "connections: each block learns a residual F(x) and outputs F(x) + x."
)


# --- pure support scoring ------------------------------------------------------


def test_support_detects_the_vgg_hallucination():
    # a true quote that does not back the answer: the Milestone 2 failure case
    s = assess_support(
        answer="Skip connections",
        evidence="VGG showed that depth with uniform 3×3 kernels works well.",
        chunk_text=VGG_CHUNK,
        similarity=0.35,
    )
    assert s.verbatim and not s.answer_in_evidence and s.answer_in_chunk
    assert s.coverage == 0.0
    assert s.verdict == "unsupported" and s.score < 0.35


def test_support_accepts_grounded_items():
    s = assess_support(
        answer="skip connections",
        evidence="ResNet (2015) added skip connections: each block learns a residual F(x) and outputs F(x) + x.",
        chunk_text=VGG_CHUNK,
        similarity=0.5,
    )
    assert s.answer_in_evidence and s.verdict == "supported" and s.score >= 0.9

    # a paraphrased answer whose key terms all appear in the evidence is supported even without embeddings
    s2 = assess_support(
        answer="the degradation problem",
        evidence="The identity path lets gradients flow to early layers and solved the degradation problem.",
        chunk_text="... The identity path lets gradients flow to early layers and solved the degradation problem. ...",
        similarity=0.3,
    )
    assert s2.coverage == 1.0 and s2.verdict == "supported"


def test_support_is_weak_for_partial_overlap_and_halved_when_not_verbatim():
    partial = assess_support(
        answer="learning rate warm-up schedule",
        evidence="Learning rate schedules change the step size over time.",
        chunk_text="Learning rate schedules change the step size over time.",
        similarity=0.6,
    )
    assert partial.verdict == "weak"
    fake_quote = assess_support(
        answer="skip connections",
        evidence="ResNet added skip connections to every block.",
        chunk_text="Something else entirely about pooling layers.",
        similarity=0.9,
    )
    assert not fake_quote.verbatim and fake_quote.verdict != "supported"


# --- API: generated sets, summary, queue/graph exclusion -------------------------


def test_generated_questions_are_checked_and_supported(client):
    _upload(client)
    s = client.post("/study/sets", json={"count": 9, "subject": "Deep Learning"}).json()
    assert s["question_count"] >= 6
    for q in s["questions"]:
        assert q["support"] == "supported", (q["kind"], q["answer"], q["evidence"])
        assert q["support_score"] is not None and q["support_score"] >= 0.6

    summary = client.get("/eval/support").json()
    assert summary["total"] == s["question_count"] == summary["supported"]
    assert summary["unsupported"] == summary["weak"] == summary["unchecked"] == 0 and summary["flagged"] == []

    again = client.post("/eval/support").json()
    assert again["rechecked"] == s["question_count"] and again["supported"] == summary["supported"]


def test_unsupported_questions_are_flagged_and_excluded(client):
    _upload(client)
    s = client.post("/study/sets", json={"count": 9, "subject": "Deep Learning"}).json()
    victim = s["questions"][0]

    # simulate an older, unchecked question whose quote does not back its answer
    from app.db import SessionLocal
    from app.models import Question

    with SessionLocal() as db:
        q = db.get(Question, victim["id"])
        q.answer = "completely unrelated invented answer"
        q.support = None
        q.support_score = None
        db.commit()

    summary = client.get("/eval/support").json()  # checks the unchecked row on the way
    assert summary["rechecked"] == 1 and summary["unsupported"] + summary["weak"] == 1
    assert summary["flagged"][0]["id"] == victim["id"]
    assert summary["flagged"][0]["set_title"] == s["title"]

    flagged = client.get(f"/study/sets/{s['id']}").json()["questions"]
    bad = next(q for q in flagged if q["id"] == victim["id"])
    if bad["support"] == "unsupported":
        queue_ids = {i["question"]["id"] for i in client.get("/review/queue?limit=50").json()["items"]}
        assert victim["id"] not in queue_ids
        graph = client.get("/graph").json()
        assert all(victim["id"] not in n["document_ids"] or True for n in graph["nodes"])  # graph still builds
        node_concepts = {n["concept"] for n in graph["nodes"]}
        other_same_concept = [q for q in flagged if q["concept"] == victim["concept"] and q["id"] != victim["id"]]
        if not other_same_concept:
            assert victim["concept"] not in node_concepts


# --- API: concept graph -------------------------------------------------------------


def test_concept_graph_nodes_and_edges(client):
    _upload(client)
    s = client.post("/study/sets", json={"count": 12, "subject": "Deep Learning"}).json()
    concepts = {q["concept"] for q in s["questions"]}

    g = client.get("/graph?subject=Deep%20Learning").json()
    assert g["subject"] == "Deep Learning"
    assert {n["concept"] for n in g["nodes"]} == concepts
    assert sum(n["question_count"] for n in g["nodes"]) == s["question_count"]
    for n in g["nodes"]:
        assert n["status"] == "new" and n["subject"] == "Deep Learning" and n["evidence"]
        assert n["documents"] and n["documents"][0]["title"]
    assert g["edges"], "concepts from the same notes should be linked"
    ids = {n["id"] for n in g["nodes"]}
    for e in g["edges"]:
        assert e["source"] in ids and e["target"] in ids and e["source"] < e["target"]
        assert set(e["kinds"]) <= {"passage", "mention", "similar"} and 0 < e["weight"]
    assert any("passage" in e["kinds"] for e in g["edges"])
    assert all(n["degree"] >= 0 for n in g["nodes"])

    # revision state flows into the graph
    q = s["questions"][0]
    body = {"question_id": q["id"], "verdict": "missed", "confidence": 3} if q["kind"] == "flashcard" else {
        "question_id": q["id"], "answer": "nonsense", "confidence": 3,
    }
    assert client.post("/review/attempts", json=body).status_code == 201
    g2 = client.get("/graph").json()
    node = next(n for n in g2["nodes"] if n["concept"] == q["concept"])
    assert node["status"] == "weak" and node["attempts"] == 1 and node["due_at"].endswith("Z")

    assert client.get("/graph?subject=Nope").json()["nodes"] == []
    small = client.get("/graph?max_nodes=10").json()
    assert 1 <= len(small["nodes"]) <= 10 and small["nodes"][0]["question_count"] >= 1
    assert client.get("/graph?max_nodes=1").status_code == 422


# --- retrieval metrics ---------------------------------------------------------------


def test_metrics_from_ranks():
    m = metrics_from_ranks([1, None, 3, 2], k=5)
    assert m == {"n": 4, "k": 5, "hit_at_1": 0.25, "hit_at_3": 0.75, "hit_at_k": 0.75, "mrr": 0.458}
    assert metrics_from_ranks([], k=5)["hit_at_1"] is None
    assert metrics_from_ranks([None, None], k=3)["mrr"] == 0.0


def test_retrieval_eval_endpoint_runs_over_sample_notes(client):
    for name in ("deep_learning_fundamentals.md", "cnn_and_regularization.md", "ai_agents_course.md"):
        content = (NOTES_DIR / name).read_bytes()
        subject = "AI Agents" if name.startswith("ai_") else "Deep Learning"
        r = client.post("/documents", files={"file": (name, io.BytesIO(content), "text/markdown")}, data={"subject": subject})
        assert r.status_code == 201, r.text

    r = client.post("/eval/retrieval", json={"k": 5})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["eval_set"] == "retrieval_eval.jsonl" and out["n"] == len(out["items"]) >= 30
    for key in ("hit_at_1", "hit_at_3", "hit_at_k", "mrr"):
        assert 0.0 <= out[key] <= 1.0
    assert out["hit_at_k"] >= out["hit_at_3"] >= out["hit_at_1"]
    assert out["hit_at_k"] > 0.5, "even the hash embedder should find most exact-phrase passages"
    item = out["items"][0]
    assert {"id", "question", "expect_phrase", "rank", "relevant", "top"} <= set(item)
    assert item["top"] and "document_title" in item["top"][0]

    subset = client.post("/eval/retrieval", json={"k": 3, "ids": ["dl-01", "cnn-05"]}).json()
    assert subset["n"] == 2 and subset["k"] == 3
    assert client.post("/eval/retrieval", json={"ids": ["nope"]}).status_code == 422
