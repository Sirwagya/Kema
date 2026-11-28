from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.cache import cache
from app.db.session import get_db, resolve_optional_viewer_role
from app.models import PracticeQuery
from app.schemas import PracticeQueryOut, ViewerRole

router = APIRouter(prefix="/api", tags=["practice-queries"])


@router.get("/practice-queries", response_model=list[PracticeQueryOut])
def list_practice_queries(
    viewer_role: ViewerRole = Depends(resolve_optional_viewer_role),
    db: Session = Depends(get_db),
) -> list[PracticeQueryOut]:
    # Practice queries are dataset-static; cache per role until ingest clears it.
    return cache.get_or_set(f"practice-queries:{viewer_role}", 300.0, lambda: _list(db, viewer_role))


def _list(db: Session, viewer_role: ViewerRole) -> list[PracticeQueryOut]:
    stmt = select(PracticeQuery).order_by(PracticeQuery.query_id)
    if viewer_role != "Manager":
        stmt = stmt.where(PracticeQuery.viewer_role == viewer_role)
    rows = db.scalars(stmt).all()
    return [PracticeQueryOut.model_validate(r, from_attributes=True) for r in rows]
