import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.config import Settings
from app.db.session import SessionLocal
from app.main import app, bootstrap_admin


def test_database_url_is_normalized_for_psycopg():
    assert Settings(database_url="postgres://u:p@h/db?sslmode=require").database_url == "postgresql+psycopg://u:p@h/db?sslmode=require"
    assert Settings(database_url="postgresql://u:p@h/db").database_url == "postgresql+psycopg://u:p@h/db"
    assert Settings(database_url="postgresql+psycopg://u:p@h/db").database_url == "postgresql+psycopg://u:p@h/db"


def test_livez_does_not_touch_the_database():
    assert TestClient(app).get("/api/livez").json() == {"status": "ok"}


def _db_up() -> bool:
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


@pytest.mark.skipif(not _db_up(), reason="database not reachable")
def test_bootstrap_admin_creates_manager_once(monkeypatch):
    from app.core.config import get_settings
    from app.main import apply_schema

    apply_schema()
    monkeypatch.setenv("KEMA_ADMIN_USERNAME", "ci-admin")
    monkeypatch.setenv("KEMA_ADMIN_PASSWORD", "a-long-test-password")
    get_settings.cache_clear()
    try:
        bootstrap_admin()
        bootstrap_admin()  # idempotent
        c = TestClient(app)
        r = c.post("/api/auth/login", json={"username": "ci-admin", "password": "a-long-test-password"})
        assert r.status_code == 200 and r.json()["role"] == "Manager"
        assert c.post("/api/auth/login", json={"username": "ci-admin", "password": "wrong-password-xx"}).status_code == 401
    finally:
        with SessionLocal() as db:
            db.execute(text("DELETE FROM app_users WHERE username = 'ci-admin'"))
            db.commit()
        get_settings.cache_clear()
