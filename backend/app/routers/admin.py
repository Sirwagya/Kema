from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import activate_rls, get_db, require_manager
from app.models import Document
from app.schemas import (
    AccessRequestAdminOut,
    AccessRequestDecisionIn,
    AdminDocAccessOut,
    AdminDocAccessUpdateIn,
    GuardrailLogEntryOut,
    ViewerRole,
    Visibility,
)

router = APIRouter(prefix="/api/admin", tags=["admin"])


def _fetch_admin_request(db: Session, request_id: str) -> dict | None:
    row = db.execute(
        text("""
            SELECT r.request_id, r.requester_role, r.question, r.reason, r.thread_id,
                   r.target_doc_id, d.title AS target_doc_title,
                   coalesce(r.target_project_id, d.project_id) AS target_project_id,
                   p.project AS target_project_name,
                   coalesce(r.approver_person_id, d.author_id) AS approver_person_id,
                   pe.name AS approver_name,
                   r.status, r.decision_note, r.created_at, r.decided_at
            FROM access_requests r
            LEFT JOIN documents d ON d.doc_id = r.target_doc_id
            LEFT JOIN projects p ON p.project_id = coalesce(r.target_project_id, d.project_id)
            LEFT JOIN people pe ON pe.person_id = coalesce(r.approver_person_id, d.author_id)
            WHERE r.request_id = :rid
        """),
        {"rid": request_id},
    ).mappings().first()
    return dict(row) if row else None


@router.get("/guardrail-log", response_model=list[GuardrailLogEntryOut])
def guardrail_log(
    limit: int = Query(default=50, ge=1, le=200),
    _manager: ViewerRole = Depends(require_manager),
    db: Session = Depends(get_db),
) -> list[GuardrailLogEntryOut]:
    # Manager-only audit trail enforced by both RBAC dependency and queries RLS.
    activate_rls(db, "Manager")
    rows = db.execute(
        text("""
            SELECT query_id, question, viewer_role, as_of, refused, flagged_input,
                   flagged_context, answer, cited_ids, latency_ms, created_at
            FROM queries
            WHERE flagged_input = true OR flagged_context = true OR refused = true
            ORDER BY created_at DESC, query_id DESC
            LIMIT :limit
        """),
        {"limit": limit},
    ).mappings()
    return [GuardrailLogEntryOut(**dict(r)) for r in rows]


@router.get("/access-requests", response_model=list[AccessRequestAdminOut])
def list_admin_access_requests(
    _manager: ViewerRole = Depends(require_manager),
    db: Session = Depends(get_db),
) -> list[AccessRequestAdminOut]:
    activate_rls(db, "Manager")
    rows = db.execute(
        text("""
            SELECT r.request_id, r.requester_role, r.question, r.reason, r.thread_id,
                   r.target_doc_id, d.title AS target_doc_title,
                   coalesce(r.target_project_id, d.project_id) AS target_project_id,
                   p.project AS target_project_name,
                   coalesce(r.approver_person_id, d.author_id) AS approver_person_id,
                   pe.name AS approver_name,
                   r.status, r.decision_note, r.created_at, r.decided_at
            FROM access_requests r
            LEFT JOIN documents d ON d.doc_id = r.target_doc_id
            LEFT JOIN projects p ON p.project_id = coalesce(r.target_project_id, d.project_id)
            LEFT JOIN people pe ON pe.person_id = coalesce(r.approver_person_id, d.author_id)
            ORDER BY (r.status = 'Pending') DESC, r.created_at DESC
            LIMIT 100
        """)
    ).mappings()
    return [AccessRequestAdminOut(**dict(r)) for r in rows]


@router.post("/access-requests/{request_id}/decide", response_model=AccessRequestAdminOut)
def decide_access_request(
    request_id: str,
    payload: AccessRequestDecisionIn,
    _manager: ViewerRole = Depends(require_manager),
    db: Session = Depends(get_db),
) -> AccessRequestAdminOut:
    activate_rls(db, "Manager")
    existing = db.execute(
        text("SELECT * FROM access_requests WHERE request_id = :rid"),
        {"rid": request_id},
    ).mappings().first()
    if existing is None:
        raise HTTPException(status_code=404, detail="Access request not found")

    doc_id = (payload.doc_id or "").strip() or existing["target_doc_id"]
    note = payload.decision_note.strip() if payload.decision_note and payload.decision_note.strip() else None

    if payload.action == "approve":
        if not doc_id:
            raise HTTPException(status_code=422, detail="Select a target document to approve access")
        doc = db.get(Document, doc_id)
        if doc is None:
            raise HTTPException(status_code=404, detail=f"Document '{doc_id}' not found")

        db.execute(
            text("""
                INSERT INTO doc_access_grants (doc_id, viewer_role, granted_by)
                VALUES (:did, :role, 'Manager')
                ON CONFLICT (doc_id, viewer_role) DO NOTHING
            """),
            {"did": doc_id, "role": existing["requester_role"]},
        )
        db.execute(
            text("""
                UPDATE access_requests
                SET status = 'Approved',
                    target_doc_id = :did,
                    target_project_id = coalesce(target_project_id, :pid),
                    approver_person_id = coalesce(approver_person_id, :aid),
                    decision_note = :note,
                    decided_at = now()
                WHERE request_id = :rid
            """),
            {
                "rid": request_id,
                "did": doc_id,
                "pid": doc.project_id,
                "aid": doc.author_id,
                "note": note,
            },
        )
    else:
        new_status = "Denied" if payload.action == "deny" else "Revoked"
        db.execute(
            text("""
                UPDATE access_requests
                SET status = :st,
                    decision_note = :note,
                    decided_at = now()
                WHERE request_id = :rid
            """),
            {"rid": request_id, "st": new_status, "note": note},
        )
        if doc_id:
            db.execute(
                text("""
                    DELETE FROM doc_access_grants
                    WHERE doc_id = :did AND viewer_role = :role
                """),
                {"did": doc_id, "role": existing["requester_role"]},
            )

    db.commit()
    updated = _fetch_admin_request(db, request_id)
    assert updated is not None
    return AccessRequestAdminOut(**updated)


def _fetch_admin_doc_access(db: Session, doc_id: str) -> AdminDocAccessOut | None:
    row = db.execute(
        text("""
            SELECT d.doc_id, d.project_id, p.project AS project_name, d.title, d.status,
                   d.visibility, d.author_id, pe.name AS author_name,
                   coalesce(
                       (SELECT array_agg(g.viewer_role ORDER BY g.viewer_role)
                        FROM doc_access_grants g WHERE g.doc_id = d.doc_id),
                       ARRAY[]::text[]
                   ) AS granted_roles
            FROM documents d
            LEFT JOIN projects p ON p.project_id = d.project_id
            LEFT JOIN people pe ON pe.person_id = d.author_id
            WHERE d.doc_id = :did
        """),
        {"did": doc_id},
    ).mappings().first()
    return AdminDocAccessOut(**dict(row)) if row else None


@router.get("/documents-access", response_model=list[AdminDocAccessOut])
def list_admin_documents_access(
    project_id: str | None = None,
    visibility: Visibility | None = None,
    q: str | None = None,
    _manager: ViewerRole = Depends(require_manager),
    db: Session = Depends(get_db),
) -> list[AdminDocAccessOut]:
    activate_rls(db, "Manager")
    search_pat = f"%{q.strip()}%" if q and q.strip() else None
    rows = db.execute(
        text("""
            SELECT d.doc_id, d.project_id, p.project AS project_name, d.title, d.status,
                   d.visibility, d.author_id, pe.name AS author_name,
                   coalesce(
                       (SELECT array_agg(g.viewer_role ORDER BY g.viewer_role)
                        FROM doc_access_grants g WHERE g.doc_id = d.doc_id),
                       ARRAY[]::text[]
                   ) AS granted_roles
            FROM documents d
            LEFT JOIN projects p ON p.project_id = d.project_id
            LEFT JOIN people pe ON pe.person_id = d.author_id
            WHERE (CAST(:project_id AS text) IS NULL OR d.project_id = :project_id)
              AND (CAST(:visibility AS text) IS NULL OR d.visibility = :visibility)
              AND (CAST(:search AS text) IS NULL OR d.doc_id ILIKE :search OR d.title ILIKE :search OR p.project ILIKE :search)
            ORDER BY (d.visibility = 'Restricted') DESC, d.project_id, d.doc_id
        """),
        {"project_id": project_id, "visibility": visibility, "search": search_pat},
    ).mappings()
    return [AdminDocAccessOut(**dict(r)) for r in rows]


@router.patch("/documents/{doc_id}/access", response_model=AdminDocAccessOut)
def update_document_access(
    doc_id: str,
    payload: AdminDocAccessUpdateIn,
    _manager: ViewerRole = Depends(require_manager),
    db: Session = Depends(get_db),
) -> AdminDocAccessOut:
    activate_rls(db, "Manager")
    if db.get(Document, doc_id) is None:
        raise HTTPException(status_code=404, detail="Document not found")

    if payload.visibility is not None:
        db.execute(
            text("UPDATE documents SET visibility = :vis WHERE doc_id = :did"),
            {"vis": payload.visibility, "did": doc_id},
        )
        db.execute(
            text("""
                UPDATE chunks SET visibility = :vis
                WHERE source_table = 'documents' AND source_id = :did
            """),
            {"vis": payload.visibility, "did": doc_id},
        )

    if payload.grant_roles is not None:
        db.execute(text("DELETE FROM doc_access_grants WHERE doc_id = :did"), {"did": doc_id})
        for role in sorted(set(payload.grant_roles)):
            if role in ("External", "Staff"):
                db.execute(
                    text("""
                        INSERT INTO doc_access_grants (doc_id, viewer_role, granted_by)
                        VALUES (:did, :role, 'Manager')
                        ON CONFLICT (doc_id, viewer_role) DO NOTHING
                    """),
                    {"did": doc_id, "role": role},
                )

    db.commit()
    updated = _fetch_admin_doc_access(db, doc_id)
    assert updated is not None
    return updated
