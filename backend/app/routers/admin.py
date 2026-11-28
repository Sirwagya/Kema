from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import get_db, require_manager
from app.schemas import (
    DocumentAuditOut,
    GuardrailLogEntryOut,
    ViewerRole,
)

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/guardrail-log", response_model=list[GuardrailLogEntryOut])
def guardrail_log(
    limit: int = Query(default=50, ge=1, le=200),
    _manager: ViewerRole = Depends(require_manager),
    db: Session = Depends(get_db),
) -> list[GuardrailLogEntryOut]:
    # Manager-only audit trail enforced by the RBAC dependency.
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


@router.get("/document-audit", response_model=list[DocumentAuditOut])
def document_audit_log(
    limit: int = Query(default=50, ge=1, le=200),
    _manager: ViewerRole = Depends(require_manager),
    db: Session = Depends(get_db),
) -> list[DocumentAuditOut]:
    rows = db.execute(
        text("SELECT * FROM document_audit ORDER BY audit_id DESC LIMIT :limit"), {"limit": limit}
    ).mappings()
    return [DocumentAuditOut(**dict(r)) for r in rows]
