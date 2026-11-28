from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import Person

router = APIRouter(prefix="/api", tags=["people"])


@router.get("/people")
def list_people(db: Session = Depends(get_db)) -> list[dict]:
    rows = db.scalars(select(Person).order_by(Person.person_id)).all()
    return [
        {"person_id": p.person_id, "name": p.name, "team": p.team, "role": p.role} for p in rows
    ]
