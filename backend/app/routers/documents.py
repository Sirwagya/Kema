from datetime import datetime

import json

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.cache import cache
from app.db.session import current_actor, get_db, require_manager, resolve_viewer_role
from app.models import Chunk, Document
from app.schemas import (
    DocStatus,
    DocumentAuditOut,
    DocumentDetailOut,
    DocumentOut,
    DocumentUpdate,
    MeetingOut,
    PersonOut,
    TaskOut,
    ViewerRole,
    Visibility,
)

router = APIRouter(prefix="/api", tags=["documents"])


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
    # Role visibility is enforced by the explicit SQL predicate below.
    search_pat = f"%{q.strip()}%" if q and q.strip() else None
    rows = db.execute(
        text("""
            SELECT d.doc_id, d.project_id, d.title, d.status, d.timestamp, d.author_id, d.visibility,
                   CASE WHEN p_doc.doc_id IS NOT NULL AND role_can_read_doc(:role, p_doc.doc_id, p_doc.visibility)
                        THEN d.supersedes_doc ELSE NULL END AS supersedes_doc,
                   d.body
            FROM documents d
            LEFT JOIN documents p_doc ON p_doc.doc_id = d.supersedes_doc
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
            SELECT d.doc_id, d.project_id, d.title, d.status, d.timestamp, d.author_id, d.visibility,
                   CASE WHEN p_doc.doc_id IS NOT NULL AND role_can_read_doc(:role, p_doc.doc_id, p_doc.visibility)
                        THEN d.supersedes_doc ELSE NULL END AS supersedes_doc,
                   d.body
            FROM documents d
            LEFT JOIN documents p_doc ON p_doc.doc_id = d.supersedes_doc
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
    doc = _visible_doc(db, doc_id, viewer_role)
    if doc is None:
        raise HTTPException(status_code=404, detail="not found")

    # Supersede chain, both directions, restricted to role-visible or granted docs.
    project_docs_rows = list(
        db.execute(
            text("""
                SELECT d.doc_id, d.project_id, d.title, d.status, d.timestamp, d.author_id, d.visibility,
                       CASE WHEN p_doc.doc_id IS NOT NULL AND role_can_read_doc(:role, p_doc.doc_id, p_doc.visibility)
                            THEN d.supersedes_doc ELSE NULL END AS supersedes_doc,
                       d.body
                FROM documents d
                LEFT JOIN documents p_doc ON p_doc.doc_id = d.supersedes_doc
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


@router.patch("/documents/{doc_id}", response_model=DocumentDetailOut)
def update_document(
    doc_id: str,
    patch: DocumentUpdate,
    manager: ViewerRole = Depends(require_manager),
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> DocumentDetailOut:
    """Manager-only edit of title, body, status and visibility (access).

    Retrieval reads derived chunks, so the document's chunks are re-chunked and
    re-embedded in the same transaction. Otherwise answers would keep citing the
    old text, or keep the old visibility on a re-classified document.
    """
    from app.services.chunking import _embed_with_fallback, chunk_body

    changes = patch.model_dump(exclude_unset=True, exclude_none=True)
    doc = db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="not found")
    if not changes:
        raise HTTPException(status_code=422, detail="no changes supplied")
    audit: dict[str, dict] = {}
    for field, value in changes.items():
        new = value.strip() if field == "title" else value
        old = getattr(doc, field)
        if new == old:
            continue
        if field == "body":
            audit[field] = {"from_chars": len(old or ""), "to_chars": len(new or "")}
        else:
            audit[field] = {"from": old, "to": new}
        setattr(doc, field, new)
    if audit:
        db.execute(
            text("INSERT INTO document_audit (doc_id, actor, actor_role, changes) VALUES (:d, :a, :r, CAST(:c AS jsonb))"),
            {"d": doc_id, "a": current_actor(authorization, db), "r": manager, "c": json.dumps(audit)},
        )

    db.query(Chunk).filter(Chunk.source_table == "documents", Chunk.source_id == doc_id).delete()
    parts = chunk_body(doc.body or "")
    if parts:
        for part, vec in zip(parts, _embed_with_fallback(parts)):
            db.add(
                Chunk(
                    source_table="documents",
                    source_id=doc.doc_id,
                    project_id=doc.project_id,
                    visibility=doc.visibility,
                    ts=doc.timestamp,
                    body=part,
                    embedding=vec,
                )
            )
    db.commit()
    cache.clear()
    return get_document(doc_id, manager, db)


@router.get("/documents/{doc_id}/audit", response_model=list[DocumentAuditOut])
def document_audit(
    doc_id: str,
    _manager: ViewerRole = Depends(require_manager),
    db: Session = Depends(get_db),
) -> list[DocumentAuditOut]:
    rows = db.execute(
        text("SELECT * FROM document_audit WHERE doc_id = :d ORDER BY audit_id DESC LIMIT 50"), {"d": doc_id}
    ).mappings()
    return [DocumentAuditOut(**dict(r)) for r in rows]
