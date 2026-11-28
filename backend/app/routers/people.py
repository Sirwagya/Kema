from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db, resolve_optional_viewer_role
from app.models import Person
from app.schemas import PersonOut, ViewerRole

router = APIRouter(prefix="/api", tags=["people"])


@router.get("/people", response_model=list[PersonOut])
def list_people(
    role: str | None = None,
    team: str | None = None,
    viewer_role: ViewerRole = Depends(resolve_optional_viewer_role),
    db: Session = Depends(get_db),
) -> list[PersonOut]:
    if viewer_role == "External":
        return []
    stmt = select(Person).order_by(Person.person_id)
    if role:
        stmt = stmt.where(Person.role == role)
    if team:
        stmt = stmt.where(Person.team == team)
    rows = db.scalars(stmt).all()
    return [PersonOut.model_validate(p, from_attributes=True) for p in rows]
