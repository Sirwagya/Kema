"""Session login for the three seeded role accounts."""
import re
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.security import verify_password
from app.core.config import get_settings
from app.core.ratelimit import login_limit
from app.db.session import get_db
from app.schemas import ViewerRole

router = APIRouter(prefix="/api/auth", tags=["auth"])

SESSION_TTL = timedelta(hours=12)
_DEMO_USERS = ("manager", "staff", "external")
_BEARER_RE = re.compile(r"^bearer\s+(.+)$", re.I)


def _extract_bearer(authorization: str | None) -> str:
    if not authorization:
        return ""
    m = _BEARER_RE.match(authorization.strip())
    return m.group(1).strip() if m else ""


class LoginIn(BaseModel):
    username: str
    password: str


class SessionOut(BaseModel):
    token: str
    username: str
    display_name: str
    role: ViewerRole


def _session_from_token(db: Session, token: str) -> dict | None:
    row = db.execute(
        text("""
            SELECT s.token, u.username, u.display_name, u.role
            FROM auth_sessions s JOIN app_users u ON u.username = s.username
            WHERE s.token = :t AND s.expires_at > now()
        """),
        {"t": token},
    ).mappings().first()
    if not row:
        return None
    if not get_settings().demo_auth and row["username"] in _DEMO_USERS:
        return None
    return dict(row)


@router.post("/login", response_model=SessionOut, dependencies=[Depends(login_limit)])
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.execute(
        text("SELECT username, password_hash, display_name, role FROM app_users WHERE username = :u"),
        {"u": body.username.strip().lower()},
    ).mappings().first()
    if not user or not verify_password(body.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid username or password")
    if not get_settings().demo_auth and user["username"] in ("manager", "staff", "external"):
        raise HTTPException(
            status_code=403,
            detail="Demo accounts are disabled on this deployment (KEMA_DEMO_AUTH=0)",
        )

    db.execute(text("DELETE FROM auth_sessions WHERE expires_at <= now()"))
    token = secrets.token_urlsafe(32)
    db.execute(
        text("INSERT INTO auth_sessions (token, username, expires_at) VALUES (:t, :u, :e)"),
        {"t": token, "u": user["username"], "e": datetime.now(timezone.utc) + SESSION_TTL},
    )
    db.commit()
    return SessionOut(
        token=token,
        username=user["username"],
        display_name=user["display_name"],
        role=user["role"],
    )


@router.get("/me", response_model=SessionOut)
def me(authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    token = _extract_bearer(authorization)
    sess = _session_from_token(db, token) if token else None
    if not sess:
        raise HTTPException(status_code=401, detail="Not signed in")
    return SessionOut(**sess)


@router.post("/logout")
def logout(authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    token = _extract_bearer(authorization)
    if token:
        db.execute(text("DELETE FROM auth_sessions WHERE token = :t"), {"t": token})
        db.commit()
    return {"ok": True}
