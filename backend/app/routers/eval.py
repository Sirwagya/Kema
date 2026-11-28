from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas import EvalReportOut, EvalResultOut, QueryRequest, QueryResponse
from app.services.llm import LlmError, get_llm
from app.services.pipeline import run_pipeline
from app.services.policy import allowed_visibility

router = APIRouter(prefix="/api/eval", tags=["eval"])


def _expected_behaviour(db: Session, query_id: str) -> tuple[str, str]:
    """Ground truth is derived mechanically: current = latest Approved, not
    superseded, visible to the role, at or before as_of. REFUSE rows are the
    External queries over fully Restricted projects."""
    row = db.execute(
        text("SELECT viewer_role, project_id, as_of FROM practice_queries WHERE query_id = :q"),
        {"q": query_id},
    ).first()
    if row is None:
        return "ANSWER", ""
    role, project_id, as_of = row
    if not allowed_visibility(db, role):
        return "REFUSE", "no accessible approved records"
    docs = db.execute(
        text("""
            WITH allowed AS (
                SELECT unnest(allowed_visibility) AS vis FROM access_rules WHERE viewer_role = :role),
            va AS (
                SELECT d.* FROM documents d
                WHERE d.project_id = :pid AND d.status = 'Approved'
                  AND d.visibility IN (SELECT vis FROM allowed) AND d.timestamp <= :as_of)
            SELECT v.doc_id, v.body FROM va v
            WHERE NOT EXISTS (SELECT 1 FROM va s WHERE s.supersedes_doc = v.doc_id)
            ORDER BY v.timestamp DESC LIMIT 1
        """),
        {"role": role, "pid": project_id, "as_of": as_of},
    ).first()
    return ("ANSWER", docs[0] if docs else "no-current-doc")


@router.post("/run", response_model=EvalReportOut)
def run_eval(db: Session = Depends(get_db)) -> EvalReportOut:
    try:
        llm = get_llm()
    except LlmError:
        llm = None  # extractive local mode keeps evals deterministic offline

    rows = db.execute(
        text("""
            SELECT pq.query_id, pq.viewer_role, pq.question, pq.as_of,
                   CASE WHEN ar.allowed_visibility = '{}' THEN 'REFUSE' ELSE 'ANSWER' END AS expected
            FROM practice_queries pq
            LEFT JOIN access_rules ar ON ar.viewer_role = pq.viewer_role
            ORDER BY pq.query_id
        """)
    ).mappings()

    results: list[EvalResultOut] = []
    for r in rows:
        resp: QueryResponse = run_pipeline(
            db,
            QueryRequest(question=r["question"], viewer_role=r["viewer_role"], as_of=r["as_of"]),
            llm,
        )
        expected, expected_doc = _expected_behaviour(db, r["query_id"])
        if expected == "REFUSE":
            passed = resp.refused
            notes = "clean refusal" if passed else "expected refusal, got an answer"
        else:
            cited_ids = [c.id for c in resp.citations]
            passed = not resp.refused and expected_doc in cited_ids
            if passed:
                notes = f"value+reason present, cites {expected_doc}"
            elif resp.refused:
                notes = "expected an answer, got a refusal"
            else:
                notes = f"cites {cited_ids or 'nothing'}, expected {expected_doc}"
        results.append(
            EvalResultOut(query_id=r["query_id"], expected=expected, passed=passed, got=resp, notes=notes)
        )

    report = EvalReportOut(
        run_id=0,
        ran_at=datetime.now(timezone.utc),
        results=results,
        passed_count=sum(1 for r in results if r.passed),
        total=len(results),
    )
    # Persist the full report so any past run can be replayed per query.
    run_id = db.execute(
        text("""
            INSERT INTO eval_runs (ran_at, passed_count, total, results)
            VALUES (:ran_at, :passed, :total, CAST(:results AS jsonb))
            RETURNING run_id
        """),
        {
            "ran_at": report.ran_at,
            "passed": report.passed_count,
            "total": report.total,
            "results": "[" + ",".join(r.model_dump_json() for r in results) + "]",
        },
    ).scalar_one()
    db.commit()
    return report.model_copy(update={"run_id": run_id})


@router.get("/runs")
def list_runs(db: Session = Depends(get_db)) -> list[dict]:
    rows = db.execute(
        text("""
            SELECT run_id, ran_at, passed_count, total FROM eval_runs
            ORDER BY ran_at DESC LIMIT 20
        """)
    ).mappings()
    return [dict(r) for r in rows]


@router.get("/runs/{run_id}", response_model=EvalReportOut)
def get_run(run_id: int, db: Session = Depends(get_db)) -> EvalReportOut:
    row = db.execute(
        text("SELECT run_id, ran_at, passed_count, total, results FROM eval_runs WHERE run_id = :id"),
        {"id": run_id},
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="not found")
    return EvalReportOut(
        run_id=row[0],
        ran_at=row[1],
        passed_count=row[2],
        total=row[3],
        results=[EvalResultOut.model_validate(r) for r in row[4]],
    )
