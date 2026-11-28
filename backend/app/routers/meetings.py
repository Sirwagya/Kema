from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import activate_rls, get_db, resolve_viewer_role
from app.schemas import MeetingOut, ViewerRole

router = APIRouter(prefix="/api", tags=["meetings"])


@router.get("/meetings", response_model=list[MeetingOut])
def list_meetings(
    viewer_role: ViewerRole = Depends(resolve_viewer_role),
    project_id: str | None = None,
    db: Session = Depends(get_db),
) -> list[MeetingOut]:
    activate_rls(db, viewer_role)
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
