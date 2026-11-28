from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas import ViewerRole

router = APIRouter(prefix="/api", tags=["meetings"])


@router.get("/meetings")
def list_meetings(
    viewer_role: ViewerRole = Query(...),
    project_id: str | None = None,
    db: Session = Depends(get_db),
) -> list[dict]:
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
    return [dict(r) for r in rows]
