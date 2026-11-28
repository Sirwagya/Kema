from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import Document, Person, Project, Task
from app.schemas import TaskCreateIn, TaskOut, ViewerRole
from app.services.chunking import next_prefixed_id

router = APIRouter(prefix="/api", tags=["tasks"])


@router.post("/tasks", response_model=TaskOut, status_code=201)
def create_task(payload: TaskCreateIn, db: Session = Depends(get_db)) -> TaskOut:
    if db.get(Project, payload.project_id) is None:
        raise HTTPException(status_code=404, detail=f"project_id '{payload.project_id}' not found")
    if payload.owner_id and db.get(Person, payload.owner_id) is None:
        raise HTTPException(status_code=404, detail=f"owner_id '{payload.owner_id}' not found")
    if payload.source_doc and db.get(Document, payload.source_doc) is None:
        raise HTTPException(status_code=404, detail=f"source_doc '{payload.source_doc}' not found")
    task_id = (payload.task_id or "").strip() or next_prefixed_id(db, "tasks", "task_id", "T")
    if db.get(Task, task_id) is not None:
        raise HTTPException(status_code=409, detail=f"task_id '{task_id}' already exists")
    task = Task(
        task_id=task_id,
        project_id=payload.project_id,
        owner_id=payload.owner_id,
        title=payload.title,
        status=payload.status,
        due_date=payload.due_date,
        source_doc=payload.source_doc,
        visibility=payload.visibility,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return TaskOut.model_validate(task, from_attributes=True)


@router.get("/tasks", response_model=list[TaskOut])
def list_tasks(
    viewer_role: ViewerRole = Query(...),
    project_id: str | None = None,
    source_doc: str | None = None,
    status: str | None = None,
    db: Session = Depends(get_db),
) -> list[TaskOut]:
    rows = db.execute(
        text("""
            SELECT t.* FROM tasks t
            JOIN access_rules a ON a.viewer_role = :role
            WHERE t.visibility = ANY(a.allowed_visibility)
              AND (CAST(:project_id AS text) IS NULL OR t.project_id = :project_id)
              AND (CAST(:source_doc AS text) IS NULL OR t.source_doc = :source_doc)
              AND (CAST(:status AS text) IS NULL OR t.status = :status)
            ORDER BY t.due_date NULLS LAST, t.task_id
        """),
        {"role": viewer_role, "project_id": project_id, "source_doc": source_doc, "status": status},
    ).mappings()
    return [TaskOut(**dict(r)) for r in rows]
