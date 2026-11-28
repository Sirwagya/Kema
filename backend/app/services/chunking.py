"""Chunk + embed document bodies, message bodies, meeting transcripts (FR2).

One chunk per record for the PS01 corpus (bodies are short paragraphs); longer
bodies are split on paragraph boundaries at ~1000 chars. Embeddings come from
the configured provider with automatic fallback to LocalHashEmbedder on error.
"""

import re
from datetime import datetime

from sqlalchemy import text as sql_text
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


def index_record_chunks(
    db: Session,
    *,
    source_table: str,
    source_id: str,
    project_id: str | None,
    visibility: str | None,
    ts: datetime | None,
    body: str | None,
) -> int:
    """Chunk and embed a single newly added document, message, or meeting."""
    parts = chunk_body(body or "")
    if not parts:
        return 0
    vectors = _embed_with_fallback(parts)
    for part, vec in zip(parts, vectors):
        db.add(
            Chunk(
                source_table=source_table,
                source_id=source_id,
                project_id=project_id,
                visibility=visibility,
                ts=ts,
                body=part,
                embedding=vec,
            )
        )
    return len(parts)


def next_prefixed_id(db: Session, table: str, col: str, prefix: str) -> str:
    """Generate the next sequential ID like D101, P021, N021, T051, M501."""
    rows = db.execute(
        sql_text(f"SELECT {col} FROM {table} WHERE {col} ~ :pat"),
        {"pat": f"^{re.escape(prefix)}[0-9]+$"},
    ).scalars()
    max_num = max((int(r[len(prefix) :]) for r in rows), default=0)
    return f"{prefix}{max_num + 1:03d}"


def rebuild_chunks(db: Session, embed, commit: bool = True) -> int:
    """Wipe and rebuild the chunks table. `embed(texts) -> vectors` batches."""
    db.execute(sql_text("TRUNCATE chunks RESTART IDENTITY"))

    records: list[dict] = []
    for table, model, id_col, body_col in SOURCES:
        for row in db.query(model).all():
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
        for r, vec in zip(records, vectors):
            db.add(Chunk(embedding=vec, **r))
    if commit:
        db.commit()
    else:
        db.flush()
    return len(records)
