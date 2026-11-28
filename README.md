# ContextPocket

**A local-first study buddy that remembers what you struggle with.**

Upload your lecture notes, articles or docs. ContextPocket splits them into passages,
indexes them on your machine, lets you ask questions grounded in your own material,
turns your notes into quizzes and flashcards that always show their source, tracks which
concepts you keep getting wrong, schedules a short daily review around them with a schedule
you can read and understand, and draws a map of how your concepts connect. It also measures
itself: every question is checked against its quoted evidence, and retrieval quality is
reported on a curated set and on a public benchmark. No paid APIs. Runs entirely on your
laptop, or on Vercel's free tier with a free Postgres (see [Deploying](#deploying-to-vercel-free-tier)).

> Built in four milestones. **All four are complete.**

## Features by milestone

| # | Milestone | Status | What you get |
| --- | --- | --- | --- |
| 1 | Knowledge library | ✅ done | Upload PDF / Markdown / text → parse → chunk → embed → store vectors next to the text. Semantic search and grounded Q&A with source passages. Subject "class" cards. |
| 2 | Quiz & flashcard generator | ✅ done | Multiple-choice, short-answer and flashcards generated from your notes (local LLM or offline rules), schema-validated, each linked to the exact passage. Study mode with instant MCQ feedback, explainable short-answer grading and flip cards. |
| 3 | Adaptive revision engine | ✅ done | Every answer is recorded with a confidence rating. Per-concept mastery, status (weak / shaky / solid / mastered) and a plain-English reason; SM-2 spaced repetition; a daily queue that puts weak concepts first and says why each card is there. |
| 4 | Concept graph & evaluation | ✅ done | Interactive concept map (nodes = concepts coloured by revision status, links = shared passage / mention / similar wording). Evidence-supports-answer check on every question, with unsupported items dropped at generation and kept out of review. Retrieval metrics (Hit@k, MRR) on a curated set and on a SQuAD sample. |

## Stack

| Layer | Choice | Why |
| --- | --- | --- |
| Frontend | Next.js 16 + TypeScript + Tailwind v4 | App-router pages, hand-drawn SVG illustrations, pastel subject cards |
| Backend | Python 3.12 + FastAPI | Typed request/response models, auto docs at `/docs` |
| Database | SQLAlchemy 2 on SQLite (local) or Postgres + pgvector (hosted) | Zero-setup single file at home; one `CP_DATABASE_URL` switches to a managed Postgres for serverless hosting |
| Document parsing | PyMuPDF (PDF), custom Markdown/text parser | Page numbers and headings are kept as metadata |
| Embeddings | `fastembed` (ONNX `BAAI/bge-small-en-v1.5`, local default) or `model2vec` (`potion-base-8M`, serverless) | ONNX runs everywhere without PyTorch, incl. Intel Macs; the static model2vec embedder is numpy-only and fits in a 250 MB function. Both measured below |
| Vector search | Embeddings stored on each chunk row; numpy exact cosine on SQLite, pgvector `<=>` on Postgres | No separate index file to keep in sync; subject/document filters apply before ranking |
| LLM (optional) | Any OpenAI-compatible endpoint: Ollama locally, a free hosted API in production | If a model answers it writes answers and quiz items from your passages; otherwise the API falls back to extractive answers and a rule-based question generator |
| Tests | pytest | Chunker, parser, full API round-trip, question generation and grading, revision, quality checks; runs on SQLite and, with `CP_DATABASE_URL`, on Postgres |

## Quick start

Prerequisites: Python 3.11/3.12, Node 20+, [`uv`](https://docs.astral.sh/uv/) (or plain `pip`).

```bash
# backend
cd backend
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -e ".[fastembed,dev]"
.venv/bin/python -m uvicorn app.main:app --reload --port 8000
```

```bash
# frontend (second terminal)
cd frontend
npm install
npm run dev
```

Open <http://localhost:3000>. The first upload downloads the embedding model (~130 MB)
into `backend/data/models/` once. The `fastembed` extra is the ONNX embedder used locally;
without it, set `CP_EMBEDDING_BACKEND=model2vec` for the lighter model the deployment uses.

Load the demo notes (deep learning + AI agents) with:

```bash
cd backend && .venv/bin/python scripts/seed.py
```

### Optional: local LLM answers

Install [Ollama](https://ollama.com) (on macOS: `brew install --cask ollama-app`, which ships the
prebuilt app plus the `ollama` CLI), open it once so the server is running on port 11434, then:

```bash
ollama pull llama3.2:3b
```

`llama3.2:3b` is a 2 GB download and runs comfortably on CPU (about 13 tokens/s on an
Intel i9; a 6-question set takes around a minute, an answer about 15 s).

The backend detects it automatically (`GET /health` → `llm_available: true`) and
switches from extractive answers to generated ones, still citing passages by number.
Quiz generation also switches to the LLM (JSON mode, strictly validated, see below).
Change the model with `CP_LLM_MODEL`.

The client speaks the OpenAI chat-completions protocol, which Ollama serves at
`/v1`, so any other OpenAI-compatible endpoint works with `CP_LLM_BASE_URL`,
`CP_LLM_API_KEY` and `CP_LLM_MODEL` (that is how the hosted deployment gets an LLM
without a GPU, see below). Availability is probed via `GET /models` and cached for 30 s.

## Configuration

All settings are environment variables prefixed `CP_` (or a `backend/.env` file):

| Variable | Default | Notes |
| --- | --- | --- |
| `CP_DATA_DIR` | `backend/data` | uploads, SQLite db, embedding-model cache |
| `CP_DATABASE_URL` | unset → SQLite file | Postgres URL (`postgres://…` is fine; the pgvector extension is created on startup). `DATABASE_URL` / `POSTGRES_URL` injected by a host are picked up too |
| `CP_EMBEDDING_BACKEND` | `fastembed` | `fastembed` \| `model2vec` \| `sentence-transformers` \| `hash` |
| `CP_EMBEDDING_MODEL` | per backend | `BAAI/bge-small-en-v1.5` for fastembed, `minishlab/potion-base-8M` for model2vec |
| `CP_CHUNK_SIZE` / `CP_CHUNK_OVERLAP` | `900` / `150` | characters |
| `CP_LLM_BASE_URL` | `http://localhost:11434/v1` | any OpenAI-compatible chat endpoint |
| `CP_LLM_API_KEY` | unset | bearer token for hosted APIs (Ollama needs none) |
| `CP_LLM_MODEL` / `CP_LLM_TIMEOUT_S` | `llama3.2:3b` / `90` | |
| `CP_CORS_ORIGINS` | localhost:3000 | only needed for browsers calling the API directly |

Frontend: `BACKEND_URL` (default `http://127.0.0.1:8000`) is proxied under `/api`. Both
`backend/.env.example` and `frontend/.env.example` list the keys.

After switching embedding backend or model, call `POST /documents/reindex`: vectors made
by another model are ignored (never compared) until then, and `/health` reports how many
chunks are indexed with the current model.

## API

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/documents` | multipart upload (`file`, optional `subject`, `title`) |
| `GET` | `/documents`, `/documents/{id}`, `/documents/{id}/chunks` | browse the library |
| `PATCH` / `DELETE` | `/documents/{id}` | rename / re-file / remove (chunks and vectors cascade) |
| `GET` | `/documents/subjects` | class cards: subject, colour, counts |
| `POST` | `/search` | `{query, k, subject?, document_ids?}` → ranked passages with scores |
| `POST` | `/ask` | same input → answer + numbered sources (`mode`: `llm` or `extractive`) |
| `POST` | `/documents/reindex` | re-embed everything (after changing the model) |
| `POST` | `/study/sets` | `{kinds, count, subject?, document_ids?, topic?, title?}` → a new practice set with its questions |
| `GET` | `/study/sets`, `/study/sets/{id}` | list sets (with per-kind counts) / fetch one with questions and sources |
| `DELETE` | `/study/sets/{id}` | remove a set |
| `POST` | `/study/grade` | `{question_id, answer}` → verdict, similarity, key-term coverage, missing terms, reference (stateless; study mode now uses `/review/attempts`) |
| `POST` | `/review/attempts` | `{question_id, answer? \| verdict?, confidence?, time_ms?}` → graded verdict, the concept's new state, and the schedule with an explanation |
| `GET` | `/review/queue` | `?subject=&limit=` → today's cards (weak → due → new → ahead), each with a reason |
| `GET` | `/review/concepts` | `?subject=&status=` → every tracked concept: mastery, status, reason, recent verdicts, due date |
| `GET` | `/review/stats` | `?subject=` → today's attempts, day streak, 7-day accuracy, status counts, 14-day history |
| `GET` | `/graph` | `?subject=&max_nodes=` → concept nodes (status, mastery, sources, evidence) and weighted edges with their kinds |
| `GET` / `POST` | `/eval/support` | grounding summary (supported / weak / unsupported) plus flagged questions; `POST` re-checks everything |
| `POST` | `/eval/retrieval` | `{k, subject?, ids?}` → Hit@1 / Hit@3 / Hit@k / MRR over `backend/eval/retrieval_eval.jsonl`, with per-question ranks |
| `GET` | `/health` | embedding model, database kind, indexed-chunk count, LLM availability/provider, question / attempt / due / weak counts |

## How ingestion works

1. **Parse.** PDFs via PyMuPDF, one block per page. Markdown is split per heading, and
   each block remembers its heading; code fences are kept intact.
2. **Chunk.** Paragraph-aware packing to ~900 characters with a 150-character overlap so
   facts on a boundary are still retrievable. Tiny trailing chunks merge upward.
3. **Embed.** Heading + text is embedded (heading context helps retrieval). Queries use
   the model's query mode (BGE adds its instruction prefix automatically).
4. **Store.** Each vector is saved on its chunk row (float32 bytes in SQLite, a pgvector
   `vector` in Postgres) together with the name of the model that made it. Search filters
   by subject/document first, then ranks exactly: one numpy matmul on SQLite, `ORDER BY
   embedding <=> query` on Postgres. Deleting a document cascades to its chunks, so there
   is no index to keep in sync.
5. **Answer.** `/ask` retrieves top-k passages, then either prompts the local LLM to
   answer *only* from them with `[n]` citations, or falls back to picking the
   highest-overlap sentences from the passages.

## How questions are generated (Milestone 2)

Every question is tied to one chunk and carries a verbatim `evidence` sentence from it,
so the UI can always show *where* a question came from.

1. **Pick passages.** With a topic, the most relevant chunks are retrieved; otherwise
   picks are spread evenly across every file in scope so a set covers the whole material.
2. **Write items.** If Ollama is running, each passage is sent with a JSON-mode prompt
   asking for MCQ / short-answer / flashcard items. Output is validated strictly: it must
   parse, an MCQ needs exactly four distinct options with the answer among them, and the
   quoted evidence must actually occur in the passage (or match a passage sentence
   closely). Anything that fails is dropped, never shown.
3. **Offline fallback.** Without an LLM, a transparent rule-based generator finds
   *definitional sentences* ("Backpropagation is the algorithm that…", "ReLU (rectified
   linear unit) outputs…") and turns them into flashcards, short-answer prompts and
   cloze-style MCQs. Distractors are other concepts from the same file, then the same
   class, and concepts only count if they recur in the notes or are explicitly defined.
   The same generator tops up a set when the LLM returns too few valid items.
4. **Grade.** MCQs are checked exactly. Free-text answers are scored with two visible
   signals: cosine similarity to the reference (same local embedding model as search) and
   coverage of the reference's key terms. The missing terms are returned so the student
   sees *what* they left out, not just a number.

## How revision works (Milestone 3)

The engine lives in `backend/app/services/revision.py` and is deliberately small and
pure so every number on the Review page can be explained.

1. **Attempts.** Every answered card becomes an `Attempt`: verdict, score, the question's
   difficulty, how long it took, and the student's self-rated **confidence** (guessing /
   fairly sure / certain), asked *before* the answer is revealed. Flashcards are
   self-rated ("Still learning" / "Got it" / "Knew it cold").
2. **Concept state is a replay.** A `ConceptState` (per class + concept) is always the
   result of replaying that concept's attempts in order. Recording an attempt appends a
   row and replays; deleting a set or document removes its attempts and replays what is
   left. Nothing can drift.
3. **Spacing is SM-2** (the Anki algorithm) with quality derived from verdict × confidence:
   certain-and-right is a 5, a lucky guess a 3, partial a 2, certain-and-wrong a 0.
   Intervals go 1 day → 3 days → interval × ease; a miss or partial answer puts the
   concept back in today's queue and lowers its ease (floor 1.3).
4. **Mastery** is a recency-weighted average of recent attempts (each older one counts
   about two-thirds of the next), skewed by difficulty: missing an easy question costs
   more than missing a hard one, and getting a hard one right earns more.
5. **Weak-concept detection** uses repeated attempts *and* those signals, strongest
   first: certain-but-wrong last time → weak immediately; missed 2 of the last 3; under
   half right; forgotten twice after learning it; missed an easy question. Then
   *mastered* (4 in a row, ≥90 %, next review ≥14 days away), *solid* (2 in a row,
   ≥75 %), otherwise *shaky* with the most useful hint ("Right once, needs a repeat to
   stick"). Every status carries its reason as text.
6. **The daily queue** takes weak concepts first (with a harder question type where one
   exists), then concepts whose review date has arrived, then never-practised ones, and
   fills any remaining room with concepts that are ahead of schedule. One question per
   concept per day, choosing the one seen least. Each card shows its reason.

The Review page shows all of this: today's queue, streak and accuracy, a 14-day activity
strip, every concept with its mastery bar / status / reason / recent verdicts / due date,
and a "How the review schedule works" panel.

## Concept map & evaluation (Milestone 4)

### The map

`GET /graph` turns the question bank into a graph (`services/graph.py`), no extra storage:

- **Nodes** are the concepts behind your questions, one per class + concept (the same key
  the revision engine uses), carrying status, mastery, the reason, the source files and a
  sample evidence sentence. Node size is the number of questions.
- **Edges** come from three explainable sources: *passage* (questions built from the same
  or an adjacent passage), *mention* (one concept's name appears in the other's evidence)
  and *similar* (nearest neighbours of "concept + evidence" in embedding space, top-3 above
  0.55).

The frontend lays it out with a ~100-line force simulation in plain SVG (`ConceptGraph.tsx`),
no graph library. Hover to highlight neighbours, click for the detail panel, and jump
straight to "Practise this" (a topic-scoped set) or the class's review queue.

### Are the questions actually grounded?

Milestone 2 checked that every evidence quote exists verbatim in the passage. That stops
invented quotes but not an invented *answer* with a real, irrelevant quote; the local 3B
model once produced *"What was added to VGG? → Skip connections"* citing a true sentence
about VGG's 3×3 kernels. `services/support.py` now scores answer ↔ evidence agreement:

| signal | meaning |
| --- | --- |
| `answer_in_evidence` | normalised answer is a substring of the quote (typical for MCQ / flashcards) |
| `coverage` | share of the answer's key terms (stemmed) that occur in the quote |
| `similarity` | cosine between answer and quote with the local embedder, rescaled so ~0.4 → 0 |

`score = 0.65·coverage + 0.35·similarity`, forced to ≥ 0.9 when the answer is inside the
quote, +0.1 if the answer appears elsewhere in the passage, halved if the quote itself is
not verbatim. ≥ 0.6 is **supported**, ≥ 0.35 **weak**, below that **unsupported**. LLM
items that come out unsupported are dropped before they are stored; existing questions are
checked lazily, flagged on the Map page, badged in study mode, and unsupported ones never
enter the review queue. The VGG item scores 0.10. Rule-based questions always pass because
their answer *is* the defined term in the quoted sentence.

### Retrieval metrics

`backend/eval/retrieval_eval.jsonl` holds 33 hand-written questions over the sample
notes, each naming a short phrase the relevant passage must contain. `POST /eval/retrieval`
(or the "Run evaluation" button on the Map page) runs the app's own search and reports:

| set | embedder | n | Hit@1 | Hit@3 | Hit@5 | MRR |
| --- | --- | --- | --- | --- | --- | --- |
| curated sample notes (900-char chunks) | bge-small (local default) | 33 | 0.97 | 1.00 | 1.00 | 0.985 |
| curated sample notes (900-char chunks) | potion-base-8M (serverless) | 33 | 0.848 | 1.00 | 1.00 | 0.914 |
| SQuAD v1.1 dev sample, 150 paragraphs, 2 questions each (seed 7) | bge-small | 299 | 0.896 | 0.960 | 0.970 | 0.927 |
| SQuAD v1.1 dev sample, same paragraphs and questions | potion-base-8M | 299 | 0.783 | 0.916 | 0.950 | 0.851 |

The two embedders are the trade-off behind the free deployment: the ONNX model is better
but needs onnxruntime, which pushes a Python serverless bundle past Vercel's 250 MB limit;
the static model2vec model is numpy-only and ~60 MB. On the curated notes it still finds the right passage in the top 3 every time; on SQuAD it gives up about 11 points of Hit@1 (both rows share the same 150 paragraphs and 299 questions, searches ~10 ms).

The SQuAD row comes from `scripts/evaluate.py --squad 150`, which downloads the public dev
set (CC BY-SA 4.0, cached under `backend/data/eval`), indexes random paragraphs as a
temporary class, asks their real questions, checks whether the right paragraph is retrieved,
and deletes the temporary documents. Searches took ~12 ms each on an Intel i9. Most misses
are questions that are meaningless out of context ("What is the time period of this
statistic?"), which is a known property of SQuAD rather than of the index.

```bash
cd backend
.venv/bin/python scripts/evaluate.py --api http://127.0.0.1:8000          # curated set
.venv/bin/python scripts/evaluate.py --api http://127.0.0.1:8000 --squad 150   # public benchmark
```

## Tests

```bash
cd backend && .venv/bin/python -m pytest                       # SQLite, hash embedder, no downloads
CP_DATABASE_URL=postgresql://postgres:pw@localhost:5432/cp .venv/bin/python -m pytest   # same suite on Postgres + pgvector
```

A throwaway Postgres with pgvector for the second line: `docker run -d -p 5432:5432 -e
POSTGRES_PASSWORD=pw -e POSTGRES_DB=cp pgvector/pgvector:pg16`.

## Deploying to Vercel (free tier)

Everything runs on Vercel's Hobby plan plus a free Postgres from the Vercel
Marketplace; nothing else to pay for. The repo becomes **two Vercel projects from one
Git repository**: the Next.js frontend and the FastAPI backend as a single Python
serverless function (`backend/api/index.py`, routed by `backend/vercel.json`).

What changes in serverless mode, all by configuration:

| Laptop | Vercel | Why |
| --- | --- | --- |
| SQLite file + vectors as bytes | Postgres + pgvector (Neon free tier) | functions have no persistent disk |
| `fastembed` ONNX bge-small (384-d) | `model2vec` potion-base-8M (256-d), cached in `/tmp` | 250 MB bundle limit; measured 296 MB with onnxruntime vs ~200 MB without |
| Ollama on `localhost:11434` | any OpenAI-compatible API with a free tier, or none | no GPU in a function; without an LLM the app uses extractive answers and rule-based questions |

**1. Backend project**

- Import the repo in Vercel, set **Root Directory** to `backend`. Framework preset: *Other*.
  Vercel installs `backend/requirements.txt` and serves `api/index.py` (ASGI).
- Storage → Marketplace → add **Neon** (free plan). It injects `DATABASE_URL` into the
  project; the backend picks it up and creates the `vector` extension and tables on the
  first request.
- Optional LLM. Create a free API key at any OpenAI-compatible provider and add:
  `CP_LLM_BASE_URL` (e.g. `https://api.groq.com/openai/v1`), `CP_LLM_API_KEY`,
  `CP_LLM_MODEL` (e.g. `llama-3.1-8b-instant`). Leave them out to run without an LLM.
- Deploy. Check `https://<backend>.vercel.app/health`: `database: "postgresql"`,
  `embedding_backend: "model2vec"`. The first request after idle downloads the 60 MB
  model into `/tmp` (a few seconds); later requests on a warm instance take milliseconds.

**2. Frontend project**

- Import the same repo again, **Root Directory** `frontend` (Next.js is auto-detected).
- Environment variable `BACKEND_URL=https://<backend>.vercel.app` (no trailing slash).
  It is read at build time by `next.config.ts`, so redeploy after changing it. The
  browser only ever talks to the frontend origin; `/api/*` is proxied server-side.

**3. Load the demo notes** into the deployed backend from your machine:

```bash
cd backend && .venv/bin/python scripts/seed.py --api https://<backend>.vercel.app
```

Limits worth knowing: Vercel caps request bodies at 4.5 MB, so very large PDFs must be
split; Hobby functions run up to 60 s (`backend/vercel.json`), which covers uploads and
hosted-LLM question sets; the Neon free tier (0.5 GB) holds tens of thousands of chunks.
Preview deployments of the frontend are protected by Vercel by default; production is
public. To keep an eye on costs: there are none, as long as both projects stay on Hobby.

## Project layout

```
backend/
  api/index.py    Vercel serverless entrypoint (imports the FastAPI app, sets serverless defaults)
  vercel.json     routes every path to that function; .vercelignore keeps data/ and tests out of the bundle
  requirements.txt  lean runtime deps for the function (mirrors pyproject's core list)
  eval/           retrieval_eval.jsonl: the curated retrieval set (ships with the API)
  app/            FastAPI app: config, db, models, schemas, routers/ (documents, search, study, review, graph, eval),
                  services/ (parsing, chunking, embeddings, vectorstore, search, llm, questions, grading,
                  revision, support, graph, evaluation)
  scripts/        seed.py (load sample notes), evaluate.py (retrieval metrics, --squad benchmark), make_sample_pdf.py
  tests/          pytest suite (hash embedder, no model download; set CP_DATABASE_URL to run it on Postgres)
frontend/
  src/app/        dashboard, library, library/[id], study, study/[id], review, review/session, map, ask, subjects/[name]
  src/components/ Nav, SubjectCard, UploadDropzone, AskPanel, SourceCard, GeneratorPanel, SetCard,
                  study/ (McqCard, ShortAnswerCard, Flashcard, ConfidencePicker, ReviewOutcome, StudySession, SessionSummary, SourcePeek),
                  review/ (ConceptList, ActivityStrip, HowItWorks), map/ (ConceptGraph, ConceptPanel, QualityPanel),
                  illustrations/
sample_data/      notes/ (demo notes used by seed.py)
```
