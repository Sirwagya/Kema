from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas import GuardrailLogEntryOut

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/guardrail-log", response_model=list[GuardrailLogEntryOut])
def guardrail_log(
    limit: int = Query(default=50, le=200),
    db: Session = Depends(get_db),
) -> list[GuardrailLogEntryOut]:
    # Every query the guardrails touched: flagged input or refused output.
    # Powers the Admin screen's GuardrailLog (B5).
    rows = db.execute(
        text("""
            SELECT query_id, question, viewer_role, as_of, refused, flagged_input,
                   answer, latency_ms, created_at
            FROM queries
            WHERE flagged_input = true OR refused = true
            ORDER BY created_at DESC
            LIMIT :limit
        """),
        {"limit": limit},
    ).mappings()
    return [GuardrailLogEntryOut(**dict(r)) for r in rows]
