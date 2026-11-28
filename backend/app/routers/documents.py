from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas import DocumentOut, ViewerRole

router = APIRouter(prefix="/api", tags=["documents"])


@router.get("/documents", response_model=list[DocumentOut])
def list_documents(
    viewer_role: ViewerRole = Query(...),
    project_id: str | None = None,
    status: str | None = None,
    db: Session = Depends(get_db),
) -> list[DocumentOut]:
    # The server applies the role filter on top of any UI filter: the frontend
    # never filters visibility itself.
    rows = db.execute(
        text("""
            SELECT d.* FROM documents d
            JOIN access_rules a ON a.viewer_role = :role
            WHERE d.visibility = ANY(a.allowed_visibility)
              AND (CAST(:project_id AS text) IS NULL OR d.project_id = :project_id)
              AND (CAST(:status AS text) IS NULL OR d.status = :status)
            ORDER BY d.timestamp DESC
        """),
        {"role": viewer_role, "project_id": project_id, "status": status},
    ).mappings()
    return [DocumentOut(**dict(r)) for r in rows]


@router.get("/documents/{doc_id}", response_model=DocumentOut)
def get_document(
    doc_id: str,
    viewer_role: ViewerRole = Query(...),
    db: Session = Depends(get_db),
) -> DocumentOut:
    # 404 (not 403) for out-of-role docs: no existence hints.
    row = db.execute(
        text("""
            SELECT d.* FROM documents d
            JOIN access_rules a ON a.viewer_role = :role
            WHERE d.doc_id = :doc_id AND d.visibility = ANY(a.allowed_visibility)
        """),
        {"role": viewer_role, "doc_id": doc_id},
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="not found")
    return DocumentOut(**dict(row._mapping))
