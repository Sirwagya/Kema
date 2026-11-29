"""Chunk + embed document bodies, message bodies, meeting transcripts (FR2).

One chunk per record for the PS01 corpus (bodies are short paragraphs); longer
bodies are split on paragraph boundaries at ~1000 chars. Embeddings come from
the configured provider with automatic fallback to LocalHashEmbedder on error.
"""

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Chunk, Document, Meeting, Message
from app.services.llm import LlmError, LocalHashEmbedder, get_embedder

CHUNK_TARGET = 1000

SOURCES = [
    ("documents", Document, "doc_id", "body"),
    ("messages", Message, "message_id", "body"),
    ("meetings", Meeting, "meeting_id", "transcript_excerpt"),
]


def chunk_body(body: str) -> list[str]:
    body = (body or "").strip()
    if not body:
        return []
    if len(body) <= CHUNK_TARGET:
        return [body]
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
    chunks: list[str] = []
    current = ""
    for p in paragraphs:
        if current and len(current) + len(p) + 2 > CHUNK_TARGET:
            chunks.append(current)
            current = p
        else:
            current = f"{current}\n\n{p}" if current else p
    if current:
        chunks.append(current)
    return chunks


def _embed_with_fallback(texts: list[str]) -> list[list[float]]:
    try:
        return get_embedder().embed_batch(texts)
    except LlmError:
        return LocalHashEmbedder(dim=get_settings().embedding_dim).embed_batch(texts)


def index_new_sources(db: Session, added_ids: dict[str, set[str]], embed) -> int:
    """Index newly imported sources in the caller's transaction."""
    records: list[dict] = []
    for table, model, id_col, body_col in SOURCES:
        if not added_ids.get(table):
            continue
        sources = select(model).where(getattr(model, id_col).in_(added_ids[table]))
        for row in db.scalars(sources):
            body = getattr(row, body_col)
            parts = chunk_body(body)
            if not parts:
                continue
            for part in parts:
                records.append(
                    {
                        "source_table": table,
                        "source_id": getattr(row, id_col),
                        "project_id": row.project_id,
                        "visibility": row.visibility,
                        "ts": row.timestamp,
                        "body": part,
                    }
                )

    if records:
        vectors = embed([r["body"] for r in records])
        for r, vec in zip(records, vectors, strict=True):
            db.add(Chunk(embedding=vec, **r))
    return len(records)
