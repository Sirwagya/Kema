from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import Message, Person, Project
from app.schemas import MessageCreateIn, MessageOut, ViewerRole
from app.services.chunking import index_record_chunks, next_prefixed_id

router = APIRouter(prefix="/api", tags=["messages"])
IST_TZ = timezone(timedelta(hours=5, minutes=30), name="IST")


@router.post("/messages", response_model=MessageOut, status_code=201)
def create_message(payload: MessageCreateIn, db: Session = Depends(get_db)) -> MessageOut:
    if db.get(Project, payload.project_id) is None:
        raise HTTPException(status_code=404, detail=f"project_id '{payload.project_id}' not found")
    if payload.author_id and db.get(Person, payload.author_id) is None:
        raise HTTPException(status_code=404, detail=f"author_id '{payload.author_id}' not found")
    message_id = (payload.message_id or "").strip() or next_prefixed_id(db, "messages", "message_id", "M")
    if db.get(Message, message_id) is not None:
        raise HTTPException(status_code=409, detail=f"message_id '{message_id}' already exists")
    ts = payload.timestamp or datetime.now(IST_TZ)
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=IST_TZ)
    msg = Message(
        message_id=message_id,
        project_id=payload.project_id,
        timestamp=ts,
        author_id=payload.author_id,
        channel=payload.channel,
        visibility=payload.visibility,
        body=payload.body,
    )
    db.add(msg)
    db.flush()
    index_record_chunks(
        db,
        source_table="messages",
        source_id=msg.message_id,
        project_id=msg.project_id,
        visibility=msg.visibility,
        ts=msg.timestamp,
        body=msg.body,
    )
    db.commit()
    db.refresh(msg)
    return MessageOut.model_validate(msg, from_attributes=True)


@router.get("/messages", response_model=list[MessageOut])
def list_messages(
    viewer_role: ViewerRole = Query(...),
    project_id: str | None = None,
    channel: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> list[MessageOut]:
    rows = db.execute(
        text("""
            SELECT m.* FROM messages m
            JOIN access_rules a ON a.viewer_role = :role
            WHERE m.visibility = ANY(a.allowed_visibility)
              AND (CAST(:project_id AS text) IS NULL OR m.project_id = :project_id)
              AND (CAST(:channel AS text) IS NULL OR m.channel = :channel)
            ORDER BY m.timestamp DESC
            LIMIT :limit
        """),
        {"role": viewer_role, "project_id": project_id, "channel": channel, "limit": limit},
    ).mappings()
    return [MessageOut(**dict(r)) for r in rows]
