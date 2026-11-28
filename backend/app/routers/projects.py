from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import Project
from app.schemas import ProjectCreateIn, ProjectOut, ViewerRole
from app.services.chunking import next_prefixed_id

router = APIRouter(prefix="/api", tags=["projects"])


@router.post("/projects", response_model=ProjectOut, status_code=201)
def create_project(payload: ProjectCreateIn, db: Session = Depends(get_db)) -> ProjectOut:
    project_id = (payload.project_id or "").strip() or next_prefixed_id(db, "projects", "project_id", "P")
    if db.get(Project, project_id) is not None:
        raise HTTPException(status_code=409, detail=f"project_id '{project_id}' already exists")
    proj = Project(project_id=project_id, project=payload.project)
    db.add(proj)
    db.commit()
    return ProjectOut(project_id=proj.project_id, project=proj.project, doc_count=0)


@router.get("/projects", response_model=list[ProjectOut])
def list_projects(
    viewer_role: ViewerRole = Query(...),
    db: Session = Depends(get_db),
) -> list[ProjectOut]:
    # Visibility-filtered: out-of-role projects return nothing at all (no
    # existence hints), per the PRD's "Staff sees nothing" choice.
    rows = db.execute(
        text("""
            SELECT p.project_id, p.project,
                   count(d.doc_id) FILTER (WHERE d.doc_id IS NOT NULL) AS doc_count
            FROM projects p
            LEFT JOIN documents d
              ON d.project_id = p.project_id
             AND d.visibility IN (
                   SELECT unnest(allowed_visibility) FROM access_rules WHERE viewer_role = :role)
            GROUP BY p.project_id, p.project
            HAVING count(d.doc_id) > 0 OR :role = 'Manager'
            ORDER BY p.project_id
        """),
        {"role": viewer_role},
    ).mappings()
    return [ProjectOut(**dict(r)) for r in rows]
