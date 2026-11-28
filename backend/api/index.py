"""Vercel entrypoint: the whole FastAPI app as one serverless function.

``vercel.json`` rewrites every path here, so the app sees the same routes as
under uvicorn.  Settings that only make sense on a read-only serverless host are
defaulted below; anything set in the Vercel dashboard still wins.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

# Only /tmp is writable on Vercel; the embedding model cache goes there.
os.environ.setdefault("CP_DATA_DIR", "/tmp/contextpocket")
os.environ.setdefault("HF_HOME", "/tmp/contextpocket/models")
# The numpy-only embedder: the ONNX one does not fit in a 250 MB function.
os.environ.setdefault("CP_EMBEDDING_BACKEND", "model2vec")
# No Ollama here. Point CP_LLM_BASE_URL / CP_LLM_API_KEY / CP_LLM_MODEL at any
# OpenAI-compatible API, or leave unset to run on the rule-based generators.
os.environ.setdefault("CP_LLM_BASE_URL", "http://127.0.0.1:9/v1")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db import init_db  # noqa: E402
from app.main import app, start_warm_up  # noqa: E402

# Vercel's ASGI bridge does not run lifespan events, so prepare eagerly per cold start.
init_db()
start_warm_up()

__all__ = ["app"]
