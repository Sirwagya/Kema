"""Login sessions: seeded role accounts, bearer-token role resolution."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db.session import SessionLocal
from app.main import app

client = TestClient(app)


def _db_up() -> bool:
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _db_up(), reason="database not reachable")


def test_login_ok_returns_role_and_token():
    res = client.post("/api/auth/login", json={"username": "manager", "password": "kema2026"})
    assert res.status_code == 200
    body = res.json()
    assert body["role"] == "Manager"
    assert body["display_name"]
    assert len(body["token"]) > 20


def test_login_bad_password_rejected():
    res = client.post("/api/auth/login", json={"username": "staff", "password": "wrong"})
    assert res.status_code == 401


def test_login_unknown_user_rejected():
    res = client.post("/api/auth/login", json={"username": "nobody", "password": "kema2026"})
    assert res.status_code == 401


def test_bearer_token_overrides_role_param():
    login = client.post("/api/auth/login", json={"username": "external", "password": "kema2026"})
    token = login.json()["token"]
    # Asks for Manager but the session is External: token wins, External sees no documents.
    res = client.get(
        "/api/documents",
        params={"viewer_role": "Manager"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    assert res.json() == []


def test_me_and_logout():
    login = client.post("/api/auth/login", json={"username": "staff", "password": "kema2026"})
    token = login.json()["token"]
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["role"] == "Staff"
    client.post("/api/auth/logout", headers={"Authorization": f"Bearer {token}"})
    me_after = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_after.status_code == 401


def test_invalid_token_rejected():
    res = client.get("/api/projects", headers={"Authorization": "Bearer not-a-real-token"})
    assert res.status_code == 401
