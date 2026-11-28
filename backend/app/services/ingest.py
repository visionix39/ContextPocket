"""Document ingestion: parse -> chunk -> embed -> store (text and vector together)."""
from __future__ import annotations

import logging
import re
import uuid
from pathlib import Path

from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import Chunk, Document
from . import vectorstore
from .chunking import chunk_blocks
from .embeddings import get_embedder
from .parsing import detect_file_type, parse_bytes

log = logging.getLogger("contextpocket.ingest")

# Pastel palette matching the dashboard cards.
PALETTE = ["coral", "aqua", "lavender", "sunny", "mint", "peach", "sky", "rose"]


def pick_color(subject: str) -> str:
    """Stable colour per subject so the same class always gets the same card."""
    h = sum(ord(c) for c in subject.lower())
    return PALETTE[h % len(PALETTE)]


def title_from_filename(filename: str) -> str:
    stem = Path(filename).stem
    stem = re.sub(r"[_\-]+", " ", stem)
    stem = re.sub(r"\s+", " ", stem).strip()
    return stem[:1].upper() + stem[1:] if stem else filename


def _store_upload(content: bytes, filename: str) -> str:
    """Keep a copy of the original file for the student. Best effort only: the text
    and embeddings in the database are all the app needs, and a serverless host may
    offer nothing more durable than /tmp."""
    settings = get_settings()
    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", filename)
    dest = settings.uploads_dir / f"{uuid.uuid4().hex[:8]}_{safe_name}"
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(content)
    except OSError as exc:
        log.warning("Could not keep a copy of %s: %s", filename, exc)
        return ""
    return str(dest)


def ingest_bytes(
    db: Session,
    *,
    filename: str,
    content: bytes,
    subject: str | None = None,
    title: str | None = None,
) -> Document:
    file_type = detect_file_type(filename)
    subject = (subject or "General").strip() or "General"

    doc = Document(
        title=(title or title_from_filename(filename)).strip(),
        filename=filename,
        stored_path=_store_upload(content, filename),
        file_type=file_type,
        subject=subject,
        color=pick_color(subject),
        status="processing",
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    doc_id, stored_path = doc.id, doc.stored_path

    try:
        _process(db, doc, content)
    except Exception:
        # Nothing useful to keep: drop the row (its chunks cascade) and the stored copy
        # so the library never shows half-ingested entries. The API reports the error.
        db.rollback()
        db.query(Chunk).filter(Chunk.document_id == doc_id).delete()
        db.query(Document).filter(Document.id == doc_id).delete()
        db.commit()
        if stored_path:
            Path(stored_path).unlink(missing_ok=True)
        raise
    return doc


def embedding_text(chunk: Chunk) -> str:
    """Heading + body, unless the body already opens with the heading line."""
    if chunk.heading and not chunk.text.startswith(chunk.heading):
        return f"{chunk.heading}\n{chunk.text}"
    return chunk.text


def _process(db: Session, doc: Document, content: bytes) -> None:
    settings = get_settings()
    blocks, page_count = parse_bytes(content, doc.file_type)
    drafts = chunk_blocks(blocks, settings.chunk_size, settings.chunk_overlap)
    if not drafts:
        raise ValueError("No readable text found in this file (is it a scanned PDF?).")

    chunks = [
        Chunk(
            document_id=doc.id,
            index=d.index,
            text=d.text,
            page=d.page,
            heading=d.heading,
            char_count=len(d.text),
        )
        for d in drafts
    ]
    db.add_all(chunks)
    db.flush()  # assign ids

    # Prefix the heading so section context is part of the embedding.
    embedder = get_embedder()
    vectors = embedder.encode([embedding_text(c) for c in chunks])
    vectorstore.store(db, chunks, vectors, model=embedder.name)

    doc.page_count = page_count
    doc.char_count = sum(len(b.text) for b in blocks)
    doc.chunk_count = len(chunks)
    doc.status = "ready"
    doc.error = None
    db.commit()


def delete_document(db: Session, doc: Document) -> None:
    if doc.stored_path:
        try:
            Path(doc.stored_path).unlink(missing_ok=True)
        except OSError:
            pass
    db.delete(doc)  # chunks (and their embeddings) cascade
    db.commit()


def rebuild_index(db: Session) -> int:
    """Re-embed every chunk with the current model (e.g. after switching backend)."""
    embedder = get_embedder()
    chunks = db.query(Chunk).order_by(Chunk.id).all()
    batch = 64
    for i in range(0, len(chunks), batch):
        part = chunks[i : i + batch]
        vectorstore.store(db, part, embedder.encode([embedding_text(c) for c in part]), model=embedder.name)
    db.commit()
    return len(chunks)
