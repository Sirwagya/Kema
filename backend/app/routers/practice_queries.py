from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import PracticeQuery
from app.schemas import PracticeQueryOut

router = APIRouter(prefix="/api", tags=["practice-queries"])


@router.get("/practice-queries", response_model=list[PracticeQueryOut])
def list_practice_queries(db: Session = Depends(get_db)) -> list[PracticeQueryOut]:
    rows = db.scalars(select(PracticeQuery).order_by(PracticeQuery.query_id)).all()
    return [PracticeQueryOut.model_validate(r, from_attributes=True) for r in rows]
