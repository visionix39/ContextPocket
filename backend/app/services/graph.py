"""Milestone 4: the concept graph.

Nodes are the concepts behind the student's questions (one node per class +
concept, the same key the revision engine uses) carrying their revision state.
Edges come from three explainable sources, strongest first:

* ``passage`` – both concepts have questions built from the same passage
  (weight 1 per shared passage) or from adjacent passages (0.5);
* ``mention`` – one concept's name appears in the other's evidence sentence;
* ``similar`` – the concepts' evidence sentences are close in embedding space
  (top-3 neighbours above a threshold).

The result is small enough to lay out in the browser with a simple force
simulation; no graph database, no external service.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from itertools import combinations

import numpy as np
from sqlalchemy.orm import Session, joinedload

from ..models import ConceptState, Document, Question
from .embeddings import get_embedder
from .ingest import pick_color
from .revision import concept_key
from .support import _norm

SIMILAR_THRESHOLD = 0.55
SIMILAR_TOP = 3
MAX_NODES = 150


@dataclass
class Node:
    id: str
    concept: str
    subject: str
    color: str
    question_count: int = 0
    document_ids: set[int] = field(default_factory=set)
    document_titles: dict[int, str] = field(default_factory=dict)
    chunk_ids: set[int] = field(default_factory=set)
    evidence: str = ""
    status: str = "new"
    mastery: float = 0.0
    reason: str = "Not practised yet"
    attempts: int = 0
    due_at: object = None
    degree: int = 0
    kinds: dict[str, int] = field(default_factory=dict)


@dataclass
class Edge:
    source: str
    target: str
    weight: float
    kinds: list[str]


def _pair(a: str, b: str) -> tuple[str, str]:
    return (a, b) if a < b else (b, a)


def build_graph(db: Session, *, subject: str | None, max_nodes: int = MAX_NODES) -> tuple[list[Node], list[Edge]]:
    q = (
        db.query(Question)
        .options(joinedload(Question.document), joinedload(Question.chunk))
        .join(Document, Question.document_id == Document.id)
    )
    if subject:
        q = q.filter(Document.subject == subject)
    questions = q.all()
    if not questions:
        return [], []

    sq = db.query(ConceptState)
    if subject:
        sq = sq.filter(ConceptState.subject == subject)
    states = {(s.subject, s.concept_key): s for s in sq.all()}

    nodes: dict[str, Node] = {}
    chunk_members: dict[int, set[str]] = {}
    chunk_pos: dict[int, tuple[int, int]] = {}  # chunk_id -> (document_id, index)
    for qn in questions:
        if qn.support == "unsupported":
            continue
        subj = qn.document.subject if qn.document else "General"
        key = concept_key(qn.concept or "Untitled")
        nid = f"{subj}::{key}"
        n = nodes.get(nid)
        if n is None:
            n = nodes[nid] = Node(id=nid, concept=(qn.concept or "Untitled").strip(), subject=subj, color=pick_color(subj))
            st = states.get((subj, key))
            if st:
                n.status, n.mastery, n.reason, n.attempts, n.due_at = st.status, st.mastery, st.reason, st.attempts, st.due_at
        n.question_count += 1
        n.kinds[qn.kind] = n.kinds.get(qn.kind, 0) + 1
        n.document_ids.add(qn.document_id)
        if qn.document:
            n.document_titles[qn.document_id] = qn.document.title
        n.chunk_ids.add(qn.chunk_id)
        if not n.evidence or (len(qn.evidence) < len(n.evidence) and len(qn.evidence) > 40):
            n.evidence = qn.evidence
        chunk_members.setdefault(qn.chunk_id, set()).add(nid)
        if qn.chunk:
            chunk_pos[qn.chunk_id] = (qn.chunk.document_id, qn.chunk.index)

    # keep the most-questioned concepts if the graph is huge
    keep = sorted(nodes.values(), key=lambda n: (-n.question_count, n.concept))[:max_nodes]
    kept = {n.id for n in keep}

    edges: dict[tuple[str, str], Edge] = {}

    def add(a: str, b: str, w: float, kind: str) -> None:
        if a == b or a not in kept or b not in kept:
            return
        p = _pair(a, b)
        e = edges.get(p)
        if e is None:
            edges[p] = Edge(p[0], p[1], w, [kind])
        else:
            e.weight = max(e.weight, w) + 0.15 * min(e.weight, w)  # reinforce, don't just sum
            if kind not in e.kinds:
                e.kinds.append(kind)

    # passage: same chunk, or neighbouring chunks of the same document
    by_pos = {pos: cid for cid, pos in chunk_pos.items()}
    for cid, members in chunk_members.items():
        for a, b in combinations(sorted(members), 2):
            add(a, b, 1.0, "passage")
        pos = chunk_pos.get(cid)
        if pos:
            nxt = by_pos.get((pos[0], pos[1] + 1))
            if nxt:
                for a in members:
                    for b in chunk_members.get(nxt, ()):
                        add(a, b, 0.5, "passage")

    # mention: concept name inside another concept's evidence
    names = {n.id: _norm(n.concept) for n in keep}
    evid = {n.id: _norm(n.evidence) for n in keep}
    for a in keep:
        na = names[a.id]
        if len(na) < 4:
            continue
        for b in keep:
            if a.id != b.id and na in evid[b.id]:
                add(a.id, b.id, 0.8, "mention")

    # similar: embedding neighbours of "concept. evidence"
    if len(keep) > 1:
        texts = [f"{n.concept}. {n.evidence}" for n in keep]
        vecs = np.asarray(get_embedder().encode(texts), dtype="float32")
        norms = np.linalg.norm(vecs, axis=1, keepdims=True)
        norms[norms == 0] = 1
        vecs = vecs / norms
        sims = vecs @ vecs.T
        for i, n in enumerate(keep):
            order = np.argsort(-sims[i])
            taken = 0
            for j in order:
                if j == i:
                    continue
                s = float(sims[i, j])
                if s < SIMILAR_THRESHOLD or taken >= SIMILAR_TOP:
                    break
                add(n.id, keep[j].id, round(s, 3), "similar")
                taken += 1

    for e in edges.values():
        nodes[e.source].degree += 1
        nodes[e.target].degree += 1
    edge_list = sorted(edges.values(), key=lambda e: -e.weight)[: max(len(keep) * 4, 40)]
    return keep, edge_list
