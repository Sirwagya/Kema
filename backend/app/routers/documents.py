from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import activate_rls, get_db, require_manager, resolve_viewer_role
from app.models import Document, Person, Project
from app.schemas import (
    DocStatus,
    DocumentCreateIn,
    DocumentDetailOut,
    DocumentOut,
    MeetingOut,
    PersonOut,
    TaskOut,
    ViewerRole,
    Visibility,
)
from app.services.chunking import index_record_chunks, next_prefixed_id

router = APIRouter(prefix="/api", tags=["documents"])
IST_TZ = timezone(timedelta(hours=5, minutes=30), name="IST")


@router.post("/documents", response_model=DocumentOut, status_code=201)
def create_document(
    payload: DocumentCreateIn,
    _manager: ViewerRole = Depends(require_manager),
    db: Session = Depends(get_db),
) -> DocumentOut:
    """Add a single document incrementally and index its chunks (Manager only)."""
    activate_rls(db, "Manager")
    if db.get(Project, payload.project_id) is None:
        raise HTTPException(status_code=404, detail=f"project_id '{payload.project_id}' not found")
    if payload.author_id and db.get(Person, payload.author_id) is None:
        raise HTTPException(status_code=404, detail=f"author_id '{payload.author_id}' not found")

    doc_id = (payload.doc_id or "").strip() or next_prefixed_id(db, "documents", "doc_id", "D")
    if db.get(Document, doc_id) is not None:
        raise HTTPException(status_code=409, detail=f"doc_id '{doc_id}' already exists")

    if payload.supersedes_doc:
        if payload.supersedes_doc == doc_id:
            raise HTTPException(status_code=422, detail="supersedes_doc cannot reference itself")
        if db.get(Document, payload.supersedes_doc) is None:
            raise HTTPException(
                status_code=404, detail=f"supersedes_doc '{payload.supersedes_doc}' not found"
            )

    ts = payload.timestamp or datetime.now(IST_TZ)
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=IST_TZ)

    doc = Document(
        doc_id=doc_id,
        project_id=payload.project_id,
        title=payload.title,
        status=payload.status,
        timestamp=ts,
        author_id=payload.author_id,
        visibility=payload.visibility,
        supersedes_doc=payload.supersedes_doc,
        body=payload.body,
    )
    db.add(doc)
    db.flush()
    index_record_chunks(
        db,
        source_table="documents",
        source_id=doc.doc_id,
        project_id=doc.project_id,
        visibility=doc.visibility,
        ts=doc.timestamp,
        body=doc.body,
    )
    db.commit()
    db.refresh(doc)
    return DocumentOut.model_validate(doc, from_attributes=True)


@router.get("/documents", response_model=list[DocumentOut])
def list_documents(
    viewer_role: ViewerRole = Depends(resolve_viewer_role),
    project_id: str | None = None,
    status: DocStatus | None = None,
    visibility: Visibility | None = None,
    as_of: datetime | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    q: str | None = None,
    db: Session = Depends(get_db),
) -> list[DocumentOut]:
    # Both Postgres RLS and explicit SQL predicate enforce role visibility.
    activate_rls(db, viewer_role)
    search_pat = f"%{q.strip()}%" if q and q.strip() else None
    rows = db.execute(
        text("""
            SELECT d.* FROM documents d
            WHERE role_can_read_doc(:role, d.doc_id, d.visibility)
              AND (CAST(:project_id AS text) IS NULL OR d.project_id = :project_id)
              AND (CAST(:status AS text) IS NULL OR d.status = :status)
              AND (CAST(:visibility AS text) IS NULL OR d.visibility = :visibility)
              AND (CAST(:as_of AS timestamptz) IS NULL OR d.timestamp <= :as_of)
              AND (CAST(:date_from AS timestamptz) IS NULL OR d.timestamp >= :date_from)
              AND (CAST(:date_to AS timestamptz) IS NULL OR d.timestamp <= :date_to)
              AND (CAST(:search AS text) IS NULL OR d.title ILIKE :search OR d.body ILIKE :search OR d.doc_id ILIKE :search)
            ORDER BY d.timestamp DESC
        """),
        {
            "role": viewer_role,
            "project_id": project_id,
            "status": status,
            "visibility": visibility,
            "as_of": as_of,
            "date_from": date_from,
            "date_to": date_to,
            "search": search_pat,
        },
    ).mappings()
    return [DocumentOut(**dict(r)) for r in rows]


def _visible_doc(db: Session, doc_id: str, viewer_role: str) -> dict | None:
    # 404 (not 403) for out-of-role docs: no existence hints.
    row = db.execute(
        text("""
            SELECT d.* FROM documents d
            WHERE d.doc_id = :doc_id AND role_can_read_doc(:role, d.doc_id, d.visibility)
        """),
        {"role": viewer_role, "doc_id": doc_id},
    ).first()
    return dict(row._mapping) if row else None


@router.get("/documents/{doc_id}", response_model=DocumentDetailOut)
def get_document(
    doc_id: str,
    viewer_role: ViewerRole = Depends(resolve_viewer_role),
    db: Session = Depends(get_db),
) -> DocumentDetailOut:
    activate_rls(db, viewer_role)
    doc = _visible_doc(db, doc_id, viewer_role)
    if doc is None:
        raise HTTPException(status_code=404, detail="not found")

    # Supersede chain, both directions, restricted to role-visible or granted docs.
    project_docs_rows = list(
        db.execute(
            text("""
                SELECT d.* FROM documents d
                WHERE d.project_id = :project_id AND role_can_read_doc(:role, d.doc_id, d.visibility)
                ORDER BY d.timestamp ASC
            """),
            {"role": viewer_role, "project_id": doc["project_id"]},
        ).mappings()
    )
    project_docs = [dict(r) for r in project_docs_rows]
    by_id = {d["doc_id"]: d for d in project_docs}

    ancestors: list[dict] = []
    cursor = doc.get("supersedes_doc")
    while cursor and cursor in by_id and cursor not in {a["doc_id"] for a in ancestors}:
        ancestors.append(by_id[cursor])
        cursor = by_id[cursor].get("supersedes_doc")

    successors: list[dict] = []
    frontier = [doc["doc_id"]]
    while frontier:
        nxt = [
            d
            for d in by_id.values()
            if d.get("supersedes_doc") in frontier and d["doc_id"] not in {s["doc_id"] for s in successors}
        ]
        successors.extend(nxt)
        frontier = [d["doc_id"] for d in nxt]
    chain = sorted([*reversed(ancestors), doc, *successors], key=lambda d: d["timestamp"])
    direct_successors = [d["doc_id"] for d in project_docs if d.get("supersedes_doc") == doc["doc_id"]]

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
        is_superseded=bool(direct_successors),
        superseded_by=direct_successors,
        project_documents=[DocumentOut(**d) for d in project_docs],
        related_tasks=[TaskOut(**dict(t)) for t in related_tasks],
        meeting=MeetingOut(**dict(meeting_row._mapping)) if meeting_row else None,
    )
