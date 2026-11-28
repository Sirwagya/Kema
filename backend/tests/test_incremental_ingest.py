"""Integration tests for incremental POST endpoints (documents, projects, meetings, tasks, messages)."""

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
def _local_mode(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "local")
    monkeypatch.setenv("EMBEDDING_PROVIDER", "local")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_create_project_doc_supersedes_and_queries_then_cleanup():
    created_proj = None
    created_doc = None
    created_meeting = None
    created_task = None
    created_msg = None
    try:
        rp = client.post("/api/projects", json={"project": "Zeta test stream"})
        assert rp.status_code == 201
        created_proj = rp.json()["project_id"]
        assert created_proj.startswith("P")

        rd = client.post("/api/documents", json={
            "project_id": created_proj,
            "title": "Decision record v1",
            "status": "Approved",
            "visibility": "Internal",
            "author_id": "U001",
            "timestamp": "2026-11-01T10:00:00+05:30",
            "body": "Final revision: cache ttl is 60 seconds, replacing 15 seconds; reason: load test benchmark.",
        })
        assert rd.status_code == 201
        created_doc = rd.json()["doc_id"]
        assert created_doc == "D101"

        rm = client.post("/api/meetings", json={
            "project_id": created_proj,
            "chair_id": "U001",
            "visibility": "Internal",
            "timestamp": "2026-11-01T12:00:00+05:30",
            "transcript_excerpt": f"Confirmed cache ttl of 60 seconds due to load test benchmark. See {created_doc}.",
        })
        assert rm.status_code == 201
        created_meeting = rm.json()["meeting_id"]

        rt = client.post("/api/tasks", json={
            "project_id": created_proj,
            "owner_id": "U006",
            "title": "Apply cache ttl",
            "source_doc": created_doc,
            "visibility": "Internal",
        })
        assert rt.status_code == 201
        created_task = rt.json()["task_id"]

        rmsg = client.post("/api/messages", json={
            "project_id": created_proj,
            "author_id": "U006",
            "channel": "chat",
            "visibility": "Internal",
            "body": "Cache ttl updated to 60 seconds.",
        })
        assert rmsg.status_code == 201
        created_msg = rmsg.json()["message_id"]

        # Verify query pipeline sees the newly indexed document + meeting right away.
        rq = client.post("/api/query", json={
            "question": "What is the current approved cache ttl for Zeta test stream?",
            "viewer_role": "Staff",
            "as_of": "2026-11-02T09:00:00+05:30",
        })
        assert rq.status_code == 200
        body = rq.json()
        assert body["refused"] is False
        assert "60 seconds" in body["answer"]
        ids = [c["id"] for c in body["citations"]]
        assert created_doc in ids
        assert created_meeting in ids
    finally:
        with SessionLocal() as db:
            for sid, tbl in [
                (created_doc, "documents"),
                (created_meeting, "meetings"),
                (created_msg, "messages"),
            ]:
                if sid:
                    db.execute(text("DELETE FROM chunks WHERE source_table = :t AND source_id = :id"), {"t": tbl, "id": sid})
            if created_task:
                db.execute(text("DELETE FROM tasks WHERE task_id = :id"), {"id": created_task})
            if created_msg:
                db.execute(text("DELETE FROM messages WHERE message_id = :id"), {"id": created_msg})
            if created_meeting:
                db.execute(text("DELETE FROM meetings WHERE meeting_id = :id"), {"id": created_meeting})
            if created_doc:
                db.execute(text("DELETE FROM documents WHERE doc_id = :id"), {"id": created_doc})
            if created_proj:
                db.execute(text("DELETE FROM projects WHERE project_id = :id"), {"id": created_proj})
            db.commit()


def test_create_document_validation_errors():
    r_missing_proj = client.post("/api/documents", json={
        "project_id": "P999",
        "title": "Bad",
        "body": "Body",
    })
    assert r_missing_proj.status_code == 404

    r_dup = client.post("/api/documents", json={
        "doc_id": "D001",
        "project_id": "P001",
        "title": "Duplicate",
        "body": "Body",
    })
    assert r_dup.status_code == 409
