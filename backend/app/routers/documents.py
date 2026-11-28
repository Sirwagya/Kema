from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas import (
    DocumentDetailOut,
    DocumentOut,
    MeetingOut,
    PersonOut,
    TaskOut,
    ViewerRole,
)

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


def _visible_doc(db: Session, doc_id: str, viewer_role: str) -> dict | None:
    # 404 (not 403) for out-of-role docs: no existence hints.
    row = db.execute(
        text("""
            SELECT d.* FROM documents d
            JOIN access_rules a ON a.viewer_role = :role
            WHERE d.doc_id = :doc_id AND d.visibility = ANY(a.allowed_visibility)
        """),
        {"role": viewer_role, "doc_id": doc_id},
    ).first()
    return dict(row._mapping) if row else None


@router.get("/documents/{doc_id}", response_model=DocumentDetailOut)
def get_document(
    doc_id: str,
    viewer_role: ViewerRole = Query(...),
    db: Session = Depends(get_db),
) -> DocumentDetailOut:
    doc = _visible_doc(db, doc_id, viewer_role)
    if doc is None:
        raise HTTPException(status_code=404, detail="not found")

    # Supersede chain, both directions, restricted to role-visible docs. The
    # dataset's projects share one visibility, so chains never cross roles.
    project_docs = db.execute(
        text("""
            SELECT d.* FROM documents d
            JOIN access_rules a ON a.viewer_role = :role
            WHERE d.project_id = :project_id AND d.visibility = ANY(a.allowed_visibility)
        """),
        {"role": viewer_role, "project_id": doc["project_id"]},
    ).mappings()
    by_id = {r["doc_id"]: dict(r) for r in project_docs}

    ancestors: list[dict] = []
    cursor = doc.get("supersedes_doc")
    while cursor and cursor in by_id and cursor not in {a["doc_id"] for a in ancestors}:
        ancestors.append(by_id[cursor])
        cursor = by_id[cursor].get("supersedes_doc")

    successors: list[dict] = []
    frontier = [doc["doc_id"]]
    while frontier:
        nxt = [d for d in by_id.values() if d.get("supersedes_doc") in frontier
               and d["doc_id"] not in {s["doc_id"] for s in successors}]
        successors.extend(nxt)
        frontier = [d["doc_id"] for d in nxt]
    chain = sorted([*reversed(ancestors), doc, *successors], key=lambda d: d["timestamp"])

    author_row = None
    if doc.get("author_id"):
        author_row = db.execute(
            text("SELECT * FROM people WHERE person_id = :p"), {"p": doc["author_id"]}
        ).mappings().first()

    related_tasks = db.execute(
        text("""
            SELECT t.* FROM tasks t
            JOIN access_rules a ON a.viewer_role = :role
            WHERE t.source_doc = :doc_id AND t.visibility = ANY(a.allowed_visibility)
            ORDER BY t.due_date NULLS LAST
        """),
        {"role": viewer_role, "doc_id": doc_id},
    ).mappings()

    meeting_row = db.execute(
        text("""
            SELECT m.* FROM meetings m
            JOIN access_rules a ON a.viewer_role = :role
            WHERE m.project_id = :project_id AND m.visibility = ANY(a.allowed_visibility)
            ORDER BY m.timestamp
            LIMIT 1
        """),
        {"role": viewer_role, "project_id": doc["project_id"]},
    ).first()

    return DocumentDetailOut(
        **doc,
        author=PersonOut(**author_row) if author_row else None,
        chain=[DocumentOut(**d) for d in chain],
        related_tasks=[TaskOut(**dict(t)) for t in related_tasks],
        meeting=MeetingOut(**dict(meeting_row._mapping)) if meeting_row else None,
    )
