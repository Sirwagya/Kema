from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas import HealthOut

router = APIRouter(prefix="/api", tags=["health"])

ROW_COUNT_TABLES = [
    "people",
    "projects",
    "documents",
    "messages",
    "tasks",
    "meetings",
    "practice_queries",
    "access_rules",
    "chunks",
    "queries",
    "eval_runs",
]

EXPECTED_COUNTS = {
    "people": 30,
    "projects": 20,
    "documents": 100,
    "messages": 500,
    "tasks": 50,
    "meetings": 20,
    "practice_queries": 14,
    "access_rules": 3,
}


@router.get("/health", response_model=HealthOut)
def health(db: Session = Depends(get_db)) -> HealthOut:
    try:
        row_counts = {
            t: db.execute(text(f"SELECT count(*) FROM {t}")).scalar_one() for t in ROW_COUNT_TABLES
        }
        total_chunks = row_counts["chunks"]
        embedded = 0
        if total_chunks:
            embedded = db.execute(
                text("SELECT count(*) FROM chunks WHERE embedding IS NOT NULL")
            ).scalar_one()
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="database unavailable") from exc
    return HealthOut(
        status="ok",
        row_counts=row_counts,
        embedding_coverage=round(embedded / total_chunks, 4) if total_chunks else 0.0,
    )
