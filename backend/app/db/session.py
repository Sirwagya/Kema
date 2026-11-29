from collections.abc import Generator
import re

from fastapi import Depends, Header, HTTPException, Query
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.schemas import ViewerRole

_DEMO_USERS = ("manager", "staff", "external")
_BEARER_RE = re.compile(r"^bearer\s+(.+)$", re.I)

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


def _extract_bearer(authorization: str | None) -> str:
    if not authorization:
        return ""
    m = _BEARER_RE.match(authorization.strip())
    return m.group(1).strip() if m else ""


def _role_from_bearer(authorization: str | None, db: Session | None = None) -> ViewerRole | None:
    """A valid session token is authoritative for the viewer role."""
    if authorization and not _extract_bearer(authorization):
        raise HTTPException(status_code=401, detail="Invalid authorization header")
    token = _extract_bearer(authorization)
    if not token:
        return None
    if db is not None:
        row = db.execute(
            text(
                "SELECT u.username, u.role FROM auth_sessions s JOIN app_users u ON u.username = s.username "
                "WHERE s.token = :t AND s.expires_at > now()"
            ),
            {"t": token},
        ).first()
    else:
        with SessionLocal() as tmp_db:
            row = tmp_db.execute(
                text(
                    "SELECT u.username, u.role FROM auth_sessions s JOIN app_users u ON u.username = s.username "
                    "WHERE s.token = :t AND s.expires_at > now()"
                ),
                {"t": token},
            ).first()
    if row is None:
        raise HTTPException(status_code=401, detail="Session expired or invalid")
    username, role = row[0], row[1]
    if not get_settings().demo_auth and username in _DEMO_USERS:
        raise HTTPException(status_code=403, detail="Demo accounts are disabled on this deployment (KEMA_DEMO_AUTH=0)")
    return role


def resolve_viewer_role(
    viewer_role: ViewerRole | None = Query(default=None),
    x_viewer_role: ViewerRole | None = Header(default=None),
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> ViewerRole:
    bearer_role = _role_from_bearer(authorization, db=db)
    if bearer_role is not None:
        return bearer_role
    if not get_settings().demo_auth:
        raise HTTPException(status_code=401, detail="Authentication required")
    role = viewer_role or x_viewer_role
    if role is None:
        raise HTTPException(status_code=422, detail="viewer_role query param or X-Viewer-Role header required")
    return role


def resolve_optional_viewer_role(
    viewer_role: ViewerRole | None = Query(default=None),
    x_viewer_role: ViewerRole | None = Header(default=None),
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> ViewerRole:
    bearer_role = _role_from_bearer(authorization, db=db)
    if bearer_role is not None:
        return bearer_role
    if not get_settings().demo_auth:
        raise HTTPException(status_code=401, detail="Authentication required")
    return viewer_role or x_viewer_role or "Staff"


def resolve_query_role(
    req_role: ViewerRole | None,
    req_has_role: bool,
    viewer_role: ViewerRole | None,
    x_viewer_role: ViewerRole | None,
    authorization: str | None,
    db: Session,
) -> ViewerRole:
    bearer_role = _role_from_bearer(authorization, db=db)
    if bearer_role is not None:
        return bearer_role
    if not get_settings().demo_auth:
        raise HTTPException(status_code=401, detail="Authentication required")
    role = (req_role if req_has_role else None) or viewer_role or x_viewer_role
    if role is None:
        raise HTTPException(status_code=422, detail="viewer_role required")
    return role


def require_manager(
    viewer_role: ViewerRole | None = Query(default=None),
    x_viewer_role: ViewerRole | None = Header(default=None),
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> ViewerRole:
    bearer_role = _role_from_bearer(authorization, db=db)
    if bearer_role is not None:
        role = bearer_role
    elif not get_settings().demo_auth:
        raise HTTPException(status_code=401, detail="Authentication required")
    else:
        role = viewer_role or x_viewer_role
    if role != "Manager":
        raise HTTPException(status_code=403, detail="Manager role required")
    return role


def current_actor(authorization: str | None, db: Session | None = None) -> str:
    """Username behind a session token, for audit trails ('manager-header' when
    the role came from a header only in demo mode)."""
    token = _extract_bearer(authorization)
    if token:
        if db is not None:
            name = db.execute(
                text("SELECT username FROM auth_sessions WHERE token = :t AND expires_at > now()"),
                {"t": token},
            ).scalar()
        else:
            with SessionLocal() as tmp_db:
                name = tmp_db.execute(
                    text("SELECT username FROM auth_sessions WHERE token = :t AND expires_at > now()"),
                    {"t": token},
                ).scalar()
        if name:
            return str(name)
    if not get_settings().demo_auth:
        raise HTTPException(status_code=401, detail="Authentication required")
    return "manager-header"
