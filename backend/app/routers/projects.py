from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas import ViewerRole

router = APIRouter(prefix="/api", tags=["projects"])


@router.get("/projects")
def list_projects(
    viewer_role: ViewerRole = Query(...),
    db: Session = Depends(get_db),
) -> list[dict]:
    # Visibility-filtered: out-of-role projects return nothing at all (no
    # existence hints), per the PRD's "Staff sees nothing" choice.
    rows = db.execute(
        text("""
            SELECT p.project_id, p.project,
                   count(d.doc_id) FILTER (WHERE d.doc_id IS NOT NULL) AS doc_count
            FROM projects p
            LEFT JOIN documents d
              ON d.project_id = p.project_id
             AND d.visibility = ANY(
                   SELECT allowed_visibility FROM access_rules WHERE viewer_role = :role)
            GROUP BY p.project_id, p.project
            HAVING count(d.doc_id) > 0 OR :role = 'Manager'
            ORDER BY p.project_id
        """),
        {"role": viewer_role},
    ).mappings()
    return [dict(r) for r in rows]
