from collections.abc import Generator

from fastapi import Header, HTTPException, Query
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.schemas import ViewerRole

engine = create_engine(get_settings().database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def activate_rls(db: Session, viewer_role: str) -> None:
    """Switch the current transaction to the NOBYPASSRLS role with app.viewer_role."""
    db.execute(text("SET LOCAL ROLE kema_app"))
    db.execute(text("SELECT set_config('app.viewer_role', :r, true)"), {"r": viewer_role})


def resolve_viewer_role(
    viewer_role: ViewerRole | None = Query(default=None),
    x_viewer_role: ViewerRole | None = Header(default=None),
) -> ViewerRole:
    role = viewer_role or x_viewer_role
    if role is None:
        raise HTTPException(status_code=422, detail="viewer_role query param or X-Viewer-Role header required")
    return role


def resolve_optional_viewer_role(
    viewer_role: ViewerRole | None = Query(default=None),
    x_viewer_role: ViewerRole | None = Header(default=None),
) -> ViewerRole:
    return viewer_role or x_viewer_role or "Staff"


def require_manager(
    viewer_role: ViewerRole | None = Query(default=None),
    x_viewer_role: ViewerRole | None = Header(default=None),
) -> ViewerRole:
    role = viewer_role or x_viewer_role
    if role != "Manager":
        raise HTTPException(status_code=403, detail="Manager role required")
    return role
