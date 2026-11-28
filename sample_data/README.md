# Sample data

Small, hand-written study notes used for demos, tests and the evaluation set.

| File | Subject | What it covers |
| --- | --- | --- |
| `notes/deep_learning_fundamentals.md` | Deep Learning | neurons, loss, gradient descent, backpropagation, init, batch norm |
| `notes/cnn_and_regularization.md` | Deep Learning | convolutions, pooling, ResNet, overfitting, dropout, weight decay, transfer learning |
| `notes/ai_agents_course.md` | AI Agents | agent loop, tools, memory/RAG, planning, evaluation, guardrails |
| `notes/deep_learning_fundamentals.pdf` | Deep Learning | PDF rendering of the first file, to exercise the PDF path |

Load them into a running backend with:

```bash
cd backend && .venv/bin/python scripts/seed.py
```

## Evaluation set

`backend/eval/retrieval_eval.jsonl` has 33 questions over these notes (14 fundamentals,
11 CNN / regularisation, 8 agents). It lives inside `backend/` so it ships with the API
wherever it is deployed. Each line names a short `expect_phrase` that a relevant passage
must contain, the note file as a fallback, and a short gold answer. `POST /eval/retrieval`
and `backend/scripts/evaluate.py` score the app's search against it (Hit@k, MRR). Add
items freely: any line starting with `#` is ignored.
