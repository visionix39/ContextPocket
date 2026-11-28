"""Measure retrieval quality against a running ContextPocket backend.

Two modes:

* default — run the curated set in ``backend/eval/retrieval_eval.jsonl``
  (upload the sample notes first with ``scripts/seed.py``) and print Hit@k / MRR
  plus every miss::

      .venv/bin/python scripts/evaluate.py [--api http://127.0.0.1:8000] [--k 5]

* ``--squad N`` — an external benchmark: download the public SQuAD v1.1 dev set
  (CC BY-SA 4.0, ~4.8 MB, cached under ``backend/data/eval``), upload N random
  paragraphs as a temporary "SQuAD sample" class, ask up to ``--per-paragraph``
  of their real questions, and report how often the right paragraph is retrieved.
  The temporary documents are deleted afterwards unless ``--keep`` is given::

      .venv/bin/python scripts/evaluate.py --squad 150 --seed 7

Nothing here uses a paid API; the "model" under test is the local embedding
index, exactly as the app uses it.
"""
from __future__ import annotations

import argparse
import io
import json
import random
import sys
import time
from pathlib import Path

import httpx

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.services.evaluation import metrics_from_ranks  # noqa: E402

SQUAD_URL = "https://raw.githubusercontent.com/rajpurkar/SQuAD-explorer/master/dataset/dev-v1.1.json"
SQUAD_CACHE = BACKEND / "data" / "eval" / "squad-dev-v1.1.json"
SQUAD_SUBJECT = "SQuAD sample"


def _print_metrics(title: str, m: dict) -> None:
    print(f"\n{title}")
    print("| n | k | Hit@1 | Hit@3 | Hit@k | MRR |")
    print("| --- | --- | --- | --- | --- | --- |")
    print(f"| {m['n']} | {m['k']} | {m['hit_at_1']:.3f} | {m['hit_at_3']:.3f} | {m['hit_at_k']:.3f} | {m['mrr']:.3f} |")


def run_curated(c: httpx.Client, k: int) -> int:
    r = c.post("/eval/retrieval", json={"k": k})
    if r.status_code != 200:
        print(f"Evaluation failed: {r.status_code} {r.text}", file=sys.stderr)
        return 1
    out = r.json()
    _print_metrics(f"Curated set ({out['eval_set']})", out)
    misses = [i for i in out["items"] if i["rank"] is None]
    late = [i for i in out["items"] if i["rank"] and i["rank"] > 1]
    if late:
        print("\nFound, but not at rank 1:")
        for i in late:
            print(f"  [{i['id']}] rank {i['rank']}: {i['question']}")
    if misses:
        print(f"\nMissed in top {k}:")
        for i in misses:
            top = i["top"][0]["document_title"] if i["top"] else "-"
            print(f"  [{i['id']}] {i['question']}  (top hit: {top})")
    return 0


def _download_squad() -> dict:
    SQUAD_CACHE.parent.mkdir(parents=True, exist_ok=True)
    if not SQUAD_CACHE.exists():
        print(f"Downloading SQuAD v1.1 dev set to {SQUAD_CACHE} …")
        with httpx.stream("GET", SQUAD_URL, timeout=120, follow_redirects=True) as r:
            r.raise_for_status()
            with SQUAD_CACHE.open("wb") as fh:
                for chunk in r.iter_bytes():
                    fh.write(chunk)
    return json.loads(SQUAD_CACHE.read_text(encoding="utf-8"))


def _wait_ready(c: httpx.Client, doc_id: int, timeout_s: float = 120) -> dict:
    t0 = time.time()
    while True:
        d = c.get(f"/documents/{doc_id}").json()
        if d["status"] in ("ready", "failed"):
            return d
        if time.time() - t0 > timeout_s:
            raise TimeoutError(f"document {doc_id} still processing after {timeout_s}s")
        time.sleep(0.5)


def run_squad(c: httpx.Client, *, n_paragraphs: int, per_paragraph: int, k: int, seed: int, keep: bool) -> int:
    data = _download_squad()
    rng = random.Random(seed)
    paragraphs = [
        (art["title"], i, p["context"], [qa for qa in p["qas"] if qa.get("answers")])
        for art in data["data"]
        for i, p in enumerate(art["paragraphs"])
        if len(p["context"]) >= 300 and p["qas"]
    ]
    rng.shuffle(paragraphs)
    chosen = paragraphs[:n_paragraphs]
    print(f"Uploading {len(chosen)} paragraphs from {len({t for t, *_ in chosen})} articles as class '{SQUAD_SUBJECT}' …")

    doc_ids: list[int] = []
    doc_for: dict[int, tuple[str, int, str, list]] = {}
    for title, idx, context, qas in chosen:
        name = f"{title.replace(' ', '_')}_{idx}.txt"
        r = c.post(
            "/documents",
            files={"file": (name, io.BytesIO(context.encode("utf-8")), "text/plain")},
            data={"subject": SQUAD_SUBJECT, "title": f"{title.replace('_', ' ')} §{idx}"},
        )
        r.raise_for_status()
        d = r.json()
        if d["status"] != "ready":
            d = _wait_ready(c, d["id"])
        if d["status"] != "ready":
            print(f"  skipped {name}: {d.get('error')}")
            continue
        doc_ids.append(d["id"])
        doc_for[d["id"]] = (title, idx, context, qas)
    print(f"Indexed {len(doc_ids)} paragraphs.")

    ranks: list[int | None] = []
    misses: list[tuple[str, str, str]] = []
    t0 = time.time()
    for doc_id, (title, idx, context, qas) in doc_for.items():
        for qa in rng.sample(qas, min(per_paragraph, len(qas))):
            hits = c.post("/search", json={"query": qa["question"], "k": k, "subject": SQUAD_SUBJECT}).json()["hits"]
            rank = next((i for i, h in enumerate(hits, start=1) if h["document_id"] == doc_id), None)
            ranks.append(rank)
            if rank is None:
                misses.append((qa["question"], title, hits[0]["document_title"] if hits else "-"))
    elapsed = time.time() - t0
    m = metrics_from_ranks(ranks, k)
    _print_metrics(f"SQuAD v1.1 dev sample: {len(doc_for)} paragraphs, {len(ranks)} questions, seed {seed}", m)
    print(f"({len(ranks)} searches in {elapsed:.1f}s, {elapsed / max(1, len(ranks)) * 1000:.0f} ms each)")
    if misses:
        print(f"\nSample of misses (expected article → top hit):")
        for q, want, got in misses[:8]:
            print(f"  {q}\n      expected {want} → got {got}")

    if keep:
        print(f"\nKept {len(doc_ids)} documents in class '{SQUAD_SUBJECT}'.")
    else:
        for doc_id in doc_ids:
            c.delete(f"/documents/{doc_id}")
        print(f"\nDeleted the {len(doc_ids)} temporary documents.")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--api", default="http://127.0.0.1:8000")
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--squad", type=int, metavar="N", help="benchmark on N random SQuAD dev paragraphs")
    ap.add_argument("--per-paragraph", type=int, default=2, help="questions per paragraph (SQuAD mode)")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--keep", action="store_true", help="keep the uploaded SQuAD paragraphs")
    args = ap.parse_args()

    with httpx.Client(base_url=args.api, timeout=600) as c:
        try:
            c.get("/health").raise_for_status()
        except httpx.HTTPError as e:
            print(f"Backend not reachable at {args.api}: {e}", file=sys.stderr)
            return 1
        if args.squad:
            return run_squad(c, n_paragraphs=args.squad, per_paragraph=args.per_paragraph, k=args.k, seed=args.seed, keep=args.keep)
        return run_curated(c, args.k)


if __name__ == "__main__":
    raise SystemExit(main())
