from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import get_db, require_manager
from app.schemas import (
    AnalyticsOut,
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


@router.get("/analytics", response_model=AnalyticsOut)
def analytics(
    _manager: ViewerRole = Depends(require_manager),
    db: Session = Depends(get_db),
) -> AnalyticsOut:
    """Usage numbers computed from the query log (every answered or refused query)."""
    head = db.execute(
        text("""
            SELECT count(*)::int AS total,
                   count(*) FILTER (WHERE created_at >= now() - interval '24 hours')::int AS last_24h,
                   coalesce(avg(refused::int), 0)::float AS refusal_rate,
                   coalesce(avg((flagged_input OR flagged_context)::int), 0)::float AS flagged_rate,
                   percentile_cont(0.5) WITHIN GROUP (ORDER BY latency_ms) AS p50,
                   percentile_cont(0.95) WITHIN GROUP (ORDER BY latency_ms) AS p95
            FROM queries
        """)
    ).mappings().one()
    by_role = {
        r["viewer_role"]: r["n"]
        for r in db.execute(text("SELECT viewer_role, count(*)::int AS n FROM queries GROUP BY 1 ORDER BY 2 DESC")).mappings()
    }
    per_day = [
        {"day": str(r["day"]), "count": r["n"], "refused": r["refused"]}
        for r in db.execute(
            text("""
                SELECT date_trunc('day', created_at)::date AS day, count(*)::int AS n,
                       count(*) FILTER (WHERE refused)::int AS refused
                FROM queries WHERE created_at >= now() - interval '7 days'
                GROUP BY 1 ORDER BY 1
            """)
        ).mappings()
    ]
    top_cited = [
        {"doc_id": r["doc_id"], "count": r["n"]}
        for r in db.execute(
            text("""
                SELECT unnest(cited_ids) AS doc_id, count(*)::int AS n
                FROM queries WHERE NOT refused AND cited_ids IS NOT NULL
                GROUP BY 1 ORDER BY 2 DESC, 1 LIMIT 5
            """)
        ).mappings()
    ]
    return AnalyticsOut(
        total_queries=head["total"],
        last_24h=head["last_24h"],
        refusal_rate=head["refusal_rate"],
        flagged_rate=head["flagged_rate"],
        p50_latency_ms=head["p50"],
        p95_latency_ms=head["p95"],
        by_role=by_role,
        per_day=per_day,
        top_cited=top_cited,
    )
