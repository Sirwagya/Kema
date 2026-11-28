"""Role-isolated chat thread history endpoints (explicit viewer_role predicates)."""

import json
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import get_db, resolve_viewer_role
from app.schemas import (
    ChatMessageOut,
    ChatThreadCreateIn,
    ChatThreadDetailOut,
    ChatThreadSummaryOut,
    Citation,
    ViewerRole,
)

router = APIRouter(prefix="/api/threads", tags=["threads"])


def _parse_citations(raw: object) -> list[Citation]:
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            raw = []
    if not isinstance(raw, list):
        return []
    return [Citation(**item) for item in raw if isinstance(item, dict)]


@router.get("", response_model=list[ChatThreadSummaryOut])
def list_threads(
    q: str | None = Query(default=None, max_length=200),
    viewer_role: ViewerRole = Depends(resolve_viewer_role),
    db: Session = Depends(get_db),
) -> list[ChatThreadSummaryOut]:
    # Optional search over thread titles and message text. Still scoped to the
    # caller's role, so it cannot surface another role's conversations.
    pattern = None
    if q and q.strip():
        escaped = q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pattern = f"%{escaped}%"
    rows = db.execute(
        text("""
            SELECT t.thread_id, t.viewer_role, t.title, t.created_at, t.updated_at,
                   count(m.msg_id)::int AS message_count
            FROM chat_threads t
            LEFT JOIN chat_messages m ON m.thread_id = t.thread_id
            WHERE t.viewer_role = :role
              AND (CAST(:pat AS text) IS NULL
                   OR t.title ILIKE :pat
                   OR EXISTS (SELECT 1 FROM chat_messages x
                              WHERE x.thread_id = t.thread_id AND x.content ILIKE :pat))
            GROUP BY t.thread_id, t.viewer_role, t.title, t.created_at, t.updated_at
            ORDER BY t.updated_at DESC, t.thread_id DESC
        """),
        {"role": viewer_role, "pat": pattern},
    ).mappings()
    return [ChatThreadSummaryOut(**dict(r)) for r in rows]


@router.post("", response_model=ChatThreadSummaryOut)
def create_thread(
    body: ChatThreadCreateIn | None = None,
    viewer_role: ViewerRole = Depends(resolve_viewer_role),
    db: Session = Depends(get_db),
) -> ChatThreadSummaryOut:
    title = ((body.title if body else None) or "New chat").strip()[:80] or "New chat"
    tid = f"t_{uuid4().hex[:12]}"
    row = db.execute(
        text("""
            INSERT INTO chat_threads (thread_id, viewer_role, title)
            VALUES (:tid, :role, :title)
            RETURNING thread_id, viewer_role, title, created_at, updated_at
        """),
        {"tid": tid, "role": viewer_role, "title": title},
    ).mappings().one()
    db.commit()
    return ChatThreadSummaryOut(**dict(row), message_count=0)


@router.get("/{thread_id}", response_model=ChatThreadDetailOut)
def get_thread(
    thread_id: str,
    viewer_role: ViewerRole = Depends(resolve_viewer_role),
    db: Session = Depends(get_db),
) -> ChatThreadDetailOut:
    thread = db.execute(
        text("""
            SELECT thread_id, viewer_role, title, created_at, updated_at
            FROM chat_threads
            WHERE thread_id = :tid AND viewer_role = :role
        """),
        {"tid": thread_id, "role": viewer_role},
    ).mappings().first()
    if thread is None:
        raise HTTPException(status_code=404, detail="Thread not found")

    msg_rows = db.execute(
        text("""
            SELECT msg_id, thread_id, sender, content, as_of, refused, citations,
                   superseded_note, guardrail_flag, context_injection_flag,
                   latency_ms, created_at
            FROM chat_messages
            WHERE thread_id = :tid
            ORDER BY msg_id ASC
        """),
        {"tid": thread_id},
    ).mappings()

    messages = [
        ChatMessageOut(
            msg_id=m["msg_id"],
            thread_id=m["thread_id"],
            sender=m["sender"],
            content=m["content"],
            as_of=m["as_of"],
            refused=m["refused"],
            citations=_parse_citations(m["citations"]),
            superseded_note=m["superseded_note"],
            guardrail_flag=m["guardrail_flag"],
            context_injection_flag=m["context_injection_flag"],
            latency_ms=m["latency_ms"],
            created_at=m["created_at"],
        )
        for m in msg_rows
    ]
    return ChatThreadDetailOut(
        **dict(thread),
        message_count=len(messages),
        messages=messages,
    )


@router.delete("/{thread_id}")
def delete_thread(
    thread_id: str,
    viewer_role: ViewerRole = Depends(resolve_viewer_role),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    res = db.execute(
        text("DELETE FROM chat_threads WHERE thread_id = :tid AND viewer_role = :role"),
        {"tid": thread_id, "role": viewer_role},
    )
    if res.rowcount == 0:
        raise HTTPException(status_code=404, detail="Thread not found")
    db.commit()
    return {"deleted": thread_id}
