"""Tests for continuous multi-turn chat threads and strict role isolation."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.config import get_settings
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


@pytest.fixture(autouse=True)
def _force_local_mode(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "local")
    monkeypatch.setenv("EMBEDDING_PROVIDER", "local")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_thread_creation_persistence_and_multi_turn_followup():
    created_tid: str | None = None
    try:
        r1 = client.post(
            "/api/query",
            json={
                "question": "What is the current approved release window for Atlas checkout?",
                "viewer_role": "Staff",
                "as_of": "2026-08-12T09:00:00+05:30",
                "thread_id": "new",
            },
        )
        assert r1.status_code == 200
        b1 = r1.json()
        assert b1["refused"] is False
        assert "Tuesday 10:00" in b1["answer"]
        created_tid = b1["thread_id"]
        assert created_tid and created_tid.startswith("t_")

        # Follow-up does NOT name "Atlas checkout"; must resolve P001 from persisted thread history.
        r2 = client.post(
            "/api/query",
            json={
                "question": "Why did it change and who wrote it?",
                "viewer_role": "Staff",
                "as_of": "2026-08-12T09:00:00+05:30",
                "thread_id": created_tid,
            },
        )
        assert r2.status_code == 200
        b2 = r2.json()
        assert b2["refused"] is False
        assert b2["thread_id"] == created_tid
        assert "customer acceptance criteria changed" in b2["answer"]
        assert "U001" in b2["answer"]
        assert "D003" in [c["id"] for c in b2["citations"]]

        listed = client.get("/api/threads", params={"viewer_role": "Staff"})
        assert listed.status_code == 200
        match = next(t for t in listed.json() if t["thread_id"] == created_tid)
        assert match["message_count"] == 4

        detail = client.get(f"/api/threads/{created_tid}", params={"viewer_role": "Staff"})
        assert detail.status_code == 200
        msgs = detail.json()["messages"]
        assert [m["sender"] for m in msgs] == ["user", "assistant", "user", "assistant"]
        assert msgs[0]["content"].startswith("What is the current approved release window")
        assert msgs[2]["content"] == "Why did it change and who wrote it?"
    finally:
        if created_tid:
            client.delete(f"/api/threads/{created_tid}", params={"viewer_role": "Staff"})


def test_threads_enforce_strict_role_isolation_across_roles():
    mgr_tid: str | None = None
    try:
        r_mgr = client.post(
            "/api/query",
            json={
                "question": "What is the current approved support coverage for Ember mobile?",
                "viewer_role": "Manager",
                "as_of": "2026-08-24T09:00:00+05:30",
                "thread_id": "new",
            },
        )
        assert r_mgr.status_code == 200
        mgr_tid = r_mgr.json()["thread_id"]
        assert mgr_tid

        # Staff cannot list, read, continue, or delete Manager's thread.
        staff_list = client.get("/api/threads", params={"viewer_role": "Staff"})
        assert staff_list.status_code == 200
        assert all(t["thread_id"] != mgr_tid for t in staff_list.json())

        assert client.get(f"/api/threads/{mgr_tid}", params={"viewer_role": "Staff"}).status_code == 404
        assert (
            client.post(
                "/api/query",
                json={
                    "question": "Why did it change?",
                    "viewer_role": "Staff",
                    "thread_id": mgr_tid,
                },
            ).status_code
            == 404
        )
        assert client.delete(f"/api/threads/{mgr_tid}", params={"viewer_role": "Staff"}).status_code == 404

        # Manager still sees and can delete their thread.
        assert client.get(f"/api/threads/{mgr_tid}", params={"viewer_role": "Manager"}).status_code == 200
        assert client.delete(f"/api/threads/{mgr_tid}", params={"viewer_role": "Manager"}).status_code == 200
        mgr_tid = None
    finally:
        if mgr_tid:
            client.delete(f"/api/threads/{mgr_tid}", params={"viewer_role": "Manager"})


def test_thread_search_is_role_scoped():
    from fastapi.testclient import TestClient
    from app.main import app

    c = TestClient(app)
    t = c.post("/api/threads", json={"title": "zzsearchprobe"}, headers={"X-Viewer-Role": "Staff"}).json()
    try:
        hit = c.get("/api/threads", params={"q": "zzsearchprobe"}, headers={"X-Viewer-Role": "Staff"}).json()
        assert [x["thread_id"] for x in hit] == [t["thread_id"]]
        other = c.get("/api/threads", params={"q": "zzsearchprobe"}, headers={"X-Viewer-Role": "Manager"}).json()
        assert other == []
        wild = c.get("/api/threads", params={"q": "%"}, headers={"X-Viewer-Role": "Staff"}).json()
        assert all("%" in x["title"] for x in wild)
    finally:
        c.delete(f"/api/threads/{t['thread_id']}", headers={"X-Viewer-Role": "Staff"})
