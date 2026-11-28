"""Milestone 4: does the evidence actually support the answer?

Milestone 2 only checked that a question's evidence sentence appears verbatim in
its source passage.  That stops invented quotes, but not an invented *answer*
backed by a real but irrelevant quote (a local LLM once claimed skip connections
were added to VGG and cited a true sentence about VGG's 3x3 kernels).

This module scores answer <-> evidence agreement with three cheap, explainable
signals and a verdict:

* ``answer_in_evidence`` – the normalised answer is a substring of the evidence
  (typical for MCQ and flashcard answers);
* ``coverage``           – share of the answer's key terms (stemmed) that occur
  in the evidence;
* ``similarity``         – cosine similarity between answer and evidence using
  the local embedding model, rescaled so ~0.4 (unrelated) maps to 0.

``score`` combines them; items below ``UNSUPPORTED_BELOW`` are dropped at
generation time and flagged if they already exist.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import asdict, dataclass

import numpy as np

from .embeddings import get_embedder
from .grading import _stem, key_terms

SUPPORTED_FROM = 0.6
UNSUPPORTED_BELOW = 0.35


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "").lower()
    return re.sub(r"[^a-z0-9 ]", "", re.sub(r"\s+", " ", s)).strip()


def _stems(text: str) -> set[str]:
    return {_stem(t) for t in key_terms(text, limit=60)}


@dataclass
class Support:
    verbatim: bool
    answer_in_evidence: bool
    answer_in_chunk: bool
    coverage: float
    similarity: float
    score: float
    verdict: str  # supported | weak | unsupported

    def as_dict(self) -> dict:
        return asdict(self)


def _cosine(a: np.ndarray, b: np.ndarray) -> float:
    na, nb = float(np.linalg.norm(a)), float(np.linalg.norm(b))
    if na == 0 or nb == 0:
        return 0.0
    return float(np.dot(a, b) / (na * nb))


def _combine(*, verbatim: bool, answer_in_evidence: bool, answer_in_chunk: bool, coverage: float, similarity: float) -> Support:
    sim_adj = max(0.0, min(1.0, (similarity - 0.4) / 0.5))
    if answer_in_evidence:
        score = max(0.9, 0.65 * coverage + 0.35 * sim_adj)
    else:
        score = 0.65 * coverage + 0.35 * sim_adj + (0.1 if answer_in_chunk else 0.0)
    if not verbatim:
        score *= 0.5
    score = round(min(1.0, score), 3)
    verdict = "supported" if score >= SUPPORTED_FROM else "weak" if score >= UNSUPPORTED_BELOW else "unsupported"
    return Support(
        verbatim=verbatim, answer_in_evidence=answer_in_evidence, answer_in_chunk=answer_in_chunk,
        coverage=round(coverage, 3), similarity=round(similarity, 3), score=score, verdict=verdict,
    )


def _signals(answer: str, evidence: str, chunk_text: str) -> tuple[bool, bool, bool, float]:
    ev_n, ch_n, an_n = _norm(evidence), _norm(chunk_text), _norm(answer)
    verbatim = bool(ev_n) and ev_n in ch_n
    answer_in_evidence = bool(an_n) and an_n in ev_n
    answer_in_chunk = bool(an_n) and an_n in ch_n
    a_terms, e_terms = _stems(answer), _stems(evidence)
    if a_terms:
        coverage = len(a_terms & e_terms) / len(a_terms)
    else:
        coverage = 1.0 if answer_in_evidence else 0.0
    return verbatim, answer_in_evidence, answer_in_chunk, coverage


def assess_support(*, answer: str, evidence: str, chunk_text: str, similarity: float | None = None) -> Support:
    verbatim, in_ev, in_ch, coverage = _signals(answer, evidence, chunk_text)
    if similarity is None:
        vecs = get_embedder().encode([answer, evidence])
        similarity = _cosine(vecs[0], vecs[1])
    return _combine(verbatim=verbatim, answer_in_evidence=in_ev, answer_in_chunk=in_ch, coverage=coverage, similarity=similarity)


def assess_many(items: list[tuple[str, str, str]]) -> list[Support]:
    """Batch version: ``items`` are (answer, evidence, chunk_text) triples; one embedding call."""
    if not items:
        return []
    texts: list[str] = []
    for answer, evidence, _ in items:
        texts.extend([answer, evidence])
    vecs = get_embedder().encode(texts)
    out: list[Support] = []
    for i, (answer, evidence, chunk_text) in enumerate(items):
        sim = _cosine(vecs[2 * i], vecs[2 * i + 1])
        out.append(assess_support(answer=answer, evidence=evidence, chunk_text=chunk_text, similarity=sim))
    return out
