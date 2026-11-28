from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas import GuardrailLogEntryOut
from app.services.chunking import rebuild_chunks
from app.services.llm import get_embedder

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/guardrail-log", response_model=list[GuardrailLogEntryOut])
def guardrail_log(
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> list[GuardrailLogEntryOut]:
    # Every query the guardrails touched: flagged input, flagged context, or refused output.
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


@router.get("/queries", response_model=list[GuardrailLogEntryOut])
def list_queries(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[GuardrailLogEntryOut]:
    rows = db.execute(
        text("""
            SELECT query_id, question, viewer_role, as_of, refused, flagged_input,
                   flagged_context, answer, cited_ids, latency_ms, created_at
            FROM queries
            ORDER BY created_at DESC, query_id DESC
            LIMIT :limit OFFSET :offset
        """),
        {"limit": limit, "offset": offset},
    ).mappings()
    return [GuardrailLogEntryOut(**dict(r)) for r in rows]


@router.post("/rebuild-chunks")
def rebuild_index(db: Session = Depends(get_db)) -> dict:
    count = rebuild_chunks(db, get_embedder().embed_batch)
    return {"status": "rebuilt", "chunks": count}
