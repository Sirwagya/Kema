from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import activate_rls, get_db, resolve_viewer_role
from app.schemas import ProjectOut, ViewerRole

router = APIRouter(prefix="/api", tags=["projects"])


@router.get("/projects", response_model=list[ProjectOut])
def list_projects(
    viewer_role: ViewerRole = Depends(resolve_viewer_role),
    db: Session = Depends(get_db),
) -> list[ProjectOut]:
    # Enforced by both Postgres RLS and explicit SQL predicate (no existence hints).
    activate_rls(db, viewer_role)
    rows = db.execute(
        text("""
            SELECT p.project_id, p.project,
                   count(d.doc_id) FILTER (WHERE d.doc_id IS NOT NULL) AS doc_count
            FROM projects p
            LEFT JOIN documents d
              ON d.project_id = p.project_id
             AND role_can_read_doc(:role, d.doc_id, d.visibility)
            GROUP BY p.project_id, p.project
            HAVING count(d.doc_id) > 0 OR :role = 'Manager'
            ORDER BY p.project_id
        """),
        {"role": viewer_role},
    ).mappings()
    return [ProjectOut(**dict(r)) for r in rows]
