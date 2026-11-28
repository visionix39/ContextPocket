"""Milestone 4: the concept graph behind the student's questions."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..db import get_db
from ..schemas import GraphEdge, GraphNode, GraphOut
from ..services.graph import build_graph

router = APIRouter(prefix="/graph", tags=["graph"])


@router.get("", response_model=GraphOut)
def get_graph(subject: str | None = None, max_nodes: int = Query(default=150, ge=10, le=400), db: Session = Depends(get_db)):
    nodes, edges = build_graph(db, subject=subject, max_nodes=max_nodes)
    return GraphOut(
        subject=subject,
        nodes=[
            GraphNode(
                id=n.id, concept=n.concept, subject=n.subject, color=n.color, question_count=n.question_count,
                kinds=n.kinds, document_ids=sorted(n.document_ids),
                documents=[{"id": i, "title": t} for i, t in sorted(n.document_titles.items())],
                evidence=n.evidence, status=n.status, mastery=n.mastery, reason=n.reason, attempts=n.attempts,
                due_at=n.due_at, degree=n.degree,
            )
            for n in nodes
        ],
        edges=[GraphEdge(source=e.source, target=e.target, weight=round(e.weight, 3), kinds=e.kinds) for e in edges],
    )
