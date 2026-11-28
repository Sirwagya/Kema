"""In-chat & API document access request endpoints (RLS-enforced per role)."""

from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import activate_rls, get_db, resolve_viewer_role
from app.schemas import AccessRequestCreateIn, AccessRequestEmployeeOut, ViewerRole
from app.services.policy import can_read_doc

router = APIRouter(prefix="/api/access-requests", tags=["access-requests"])


def _row_to_employee_out(db: Session, viewer_role: str, row: dict) -> AccessRequestEmployeeOut:
    status = row["status"]
    target_doc_id = row.get("target_doc_id")
    granted_doc_id: str | None = None
    granted_doc_title: str | None = None
    if status == "Approved" and target_doc_id:
        doc_row = db.execute(
            text("SELECT doc_id, title, visibility FROM documents WHERE doc_id = :did"),
            {"did": target_doc_id},
        ).mappings().first()
        if doc_row and can_read_doc(db, viewer_role, doc_row["doc_id"], doc_row["visibility"]):
            granted_doc_id = doc_row["doc_id"]
            granted_doc_title = doc_row["title"] or doc_row["doc_id"]

    approver_label = (
        "Document Owner (Manager)" if target_doc_id else "Workspace Admin (Manager)"
    )
    return AccessRequestEmployeeOut(
        request_id=row["request_id"],
        requester_role=row["requester_role"],
        question=row["question"],
        reason=row.get("reason"),
        status=status,
        approver_label=approver_label,
        granted_doc_id=granted_doc_id,
        granted_doc_title=granted_doc_title,
        decision_note=row.get("decision_note"),
        created_at=row["created_at"],
        decided_at=row.get("decided_at"),
    )


def submit_access_request(
    db: Session,
    viewer_role: ViewerRole,
    *,
    search_text: str,
    display_question: str,
    reason: str | None = None,
    thread_id: str | None = None,
) -> AccessRequestEmployeeOut:
    """Resolve target doc/owner via SECURITY DEFINER helper and create/reuse Pending request."""
    target = db.execute(
        text("SELECT doc_id, project_id, approver_person_id FROM resolve_access_request_target(:q)"),
        {"q": search_text},
    ).mappings().first()
    target_doc_id = target["doc_id"] if target else None
    target_project_id = target["project_id"] if target else None
    approver_person_id = target["approver_person_id"] if target else None

    if target_doc_id:
        existing = db.execute(
            text("""
                SELECT * FROM access_requests
                WHERE requester_role = :role AND target_doc_id = :did AND status = 'Pending'
                ORDER BY created_at DESC LIMIT 1
            """),
            {"role": viewer_role, "did": target_doc_id},
        ).mappings().first()
    else:
        existing = db.execute(
            text("""
                SELECT * FROM access_requests
                WHERE requester_role = :role AND target_doc_id IS NULL AND question = :q AND status = 'Pending'
                ORDER BY created_at DESC LIMIT 1
            """),
            {"role": viewer_role, "q": display_question},
        ).mappings().first()

    if existing is not None:
        return _row_to_employee_out(db, viewer_role, dict(existing))

    rid = f"AR-{uuid4().hex[:6].upper()}"
    cleaned_reason = reason.strip() if reason and reason.strip() else None
    row = db.execute(
        text("""
            INSERT INTO access_requests (
                request_id, requester_role, question, reason, thread_id,
                target_doc_id, target_project_id, approver_person_id, status
            ) VALUES (
                :rid, :role, :question, :reason, :tid,
                :doc_id, :project_id, :approver_id, 'Pending'
            )
            RETURNING *
        """),
        {
            "rid": rid,
            "role": viewer_role,
            "question": display_question,
            "reason": cleaned_reason,
            "tid": thread_id,
            "doc_id": target_doc_id,
            "project_id": target_project_id,
            "approver_id": approver_person_id,
        },
    ).mappings().one()
    return _row_to_employee_out(db, viewer_role, dict(row))


@router.post("", response_model=AccessRequestEmployeeOut, status_code=201)
def create_access_request(
    payload: AccessRequestCreateIn,
    viewer_role: ViewerRole = Depends(resolve_viewer_role),
    db: Session = Depends(get_db),
) -> AccessRequestEmployeeOut:
    if viewer_role == "Manager":
        raise HTTPException(status_code=400, detail="Manager already has full access to all documents")
    activate_rls(db, viewer_role)
    created = submit_access_request(
        db,
        viewer_role,
        search_text=payload.question,
        display_question=payload.question,
        reason=payload.reason,
        thread_id=payload.thread_id,
    )
    db.commit()
    return created


@router.get("", response_model=list[AccessRequestEmployeeOut])
def list_my_access_requests(
    viewer_role: ViewerRole = Depends(resolve_viewer_role),
    db: Session = Depends(get_db),
) -> list[AccessRequestEmployeeOut]:
    activate_rls(db, viewer_role)
    rows = db.execute(
        text("""
            SELECT * FROM access_requests
            WHERE requester_role = :role
            ORDER BY created_at DESC
            LIMIT 50
        """),
        {"role": viewer_role},
    ).mappings()
    return [_row_to_employee_out(db, viewer_role, dict(r)) for r in rows]
