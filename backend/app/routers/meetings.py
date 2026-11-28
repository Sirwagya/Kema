from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import Meeting, Person, Project
from app.schemas import MeetingCreateIn, MeetingOut, ViewerRole
from app.services.chunking import index_record_chunks, next_prefixed_id

router = APIRouter(prefix="/api", tags=["meetings"])
IST_TZ = timezone(timedelta(hours=5, minutes=30), name="IST")


@router.post("/meetings", response_model=MeetingOut, status_code=201)
def create_meeting(payload: MeetingCreateIn, db: Session = Depends(get_db)) -> MeetingOut:
    if db.get(Project, payload.project_id) is None:
        raise HTTPException(status_code=404, detail=f"project_id '{payload.project_id}' not found")
    if payload.chair_id and db.get(Person, payload.chair_id) is None:
        raise HTTPException(status_code=404, detail=f"chair_id '{payload.chair_id}' not found")
    meeting_id = (payload.meeting_id or "").strip() or next_prefixed_id(db, "meetings", "meeting_id", "N")
    if db.get(Meeting, meeting_id) is not None:
        raise HTTPException(status_code=409, detail=f"meeting_id '{meeting_id}' already exists")
    ts = payload.timestamp or datetime.now(IST_TZ)
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=IST_TZ)
    meeting = Meeting(
        meeting_id=meeting_id,
        project_id=payload.project_id,
        timestamp=ts,
        chair_id=payload.chair_id,
        visibility=payload.visibility,
        transcript_excerpt=payload.transcript_excerpt,
    )
    db.add(meeting)
    db.flush()
    index_record_chunks(
        db,
        source_table="meetings",
        source_id=meeting.meeting_id,
        project_id=meeting.project_id,
        visibility=meeting.visibility,
        ts=meeting.timestamp,
        body=meeting.transcript_excerpt,
    )
    db.commit()
    db.refresh(meeting)
    return MeetingOut.model_validate(meeting, from_attributes=True)


@router.get("/meetings", response_model=list[MeetingOut])
def list_meetings(
    viewer_role: ViewerRole = Query(...),
    project_id: str | None = None,
    db: Session = Depends(get_db),
) -> list[MeetingOut]:
    rows = db.execute(
        text("""
            SELECT m.* FROM meetings m
            JOIN access_rules a ON a.viewer_role = :role
            WHERE m.visibility = ANY(a.allowed_visibility)
              AND (CAST(:project_id AS text) IS NULL OR m.project_id = :project_id)
            ORDER BY m.timestamp DESC
        """),
        {"role": viewer_role, "project_id": project_id},
    ).mappings()
    return [MeetingOut(**dict(r)) for r in rows]
