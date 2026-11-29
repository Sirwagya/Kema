from collections.abc import Generator

from fastapi import Header, HTTPException, Query
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.schemas import ViewerRole

# prepare_threshold=None: Neon's pooled endpoint is PgBouncer in transaction
# mode, which breaks psycopg's automatic server-side prepared statements.
# pool_recycle/pre_ping: Neon scales to zero and drops idle connections.
engine = create_engine(
    get_settings().database_url,
    pool_pre_ping=True,
    pool_recycle=300,
    pool_size=5,
    max_overflow=5,
    connect_args={"prepare_threshold": None},
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _role_from_bearer(authorization: str | None) -> ViewerRole | None:
    """A valid session token is authoritative for the viewer role."""
    token = (authorization or "").removeprefix("Bearer ").strip()
    if not token:
        return None
    with SessionLocal() as db:
        role = db.execute(
            text(
                "SELECT u.role FROM auth_sessions s JOIN app_users u ON u.username = s.username "
                "WHERE s.token = :t AND s.expires_at > now()"
            ),
            {"t": token},
        ).scalar()
    if role is None:
        raise HTTPException(status_code=401, detail="Session expired or invalid")
    return role


def resolve_viewer_role(
    viewer_role: ViewerRole | None = Query(default=None),
    x_viewer_role: ViewerRole | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> ViewerRole:
    role = _role_from_bearer(authorization) or viewer_role or x_viewer_role
    if role is None:
        raise HTTPException(status_code=422, detail="viewer_role query param or X-Viewer-Role header required")
    return role


def resolve_optional_viewer_role(
    viewer_role: ViewerRole | None = Query(default=None),
    x_viewer_role: ViewerRole | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> ViewerRole:
    return _role_from_bearer(authorization) or viewer_role or x_viewer_role or "Staff"


def require_manager(
    viewer_role: ViewerRole | None = Query(default=None),
    x_viewer_role: ViewerRole | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> ViewerRole:
    role = _role_from_bearer(authorization) or viewer_role or x_viewer_role
    if role != "Manager":
        raise HTTPException(status_code=403, detail="Manager role required")
    return role


def current_actor(authorization: str | None) -> str:
    """Username behind a session token, for audit trails ('manager-header' when
    the role came from a header only, e.g. in tests)."""
    token = (authorization or "").removeprefix("Bearer ").strip()
    if token:
        with SessionLocal() as db:
            name = db.execute(
                text("SELECT username FROM auth_sessions WHERE token = :t AND expires_at > now()"),
                {"t": token},
            ).scalar()
        if name:
            return str(name)
    return "manager-header"
