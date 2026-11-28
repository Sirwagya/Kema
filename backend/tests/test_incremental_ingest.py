"""Integration tests for incremental document creation (POST /api/documents)."""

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


def test_create_document_supersedes_and_queries_then_cleanup():
    created_doc = None
    try:
        rd = client.post(
            "/api/documents",
            headers={"X-Viewer-Role": "Manager"},
            json={
                "project_id": "P001",
                "title": "Decision record v3",
                "status": "Approved",
                "visibility": "Internal",
                "author_id": "U001",
                "supersedes_doc": "D003",
                "timestamp": "2026-11-01T10:00:00+05:30",
                "body": "Final revision: release window is Wednesday 11:00, replacing Tuesday 10:00; reason: partner SLA alignment.",
            },
        )
        assert rd.status_code == 201
        created_doc = rd.json()["doc_id"]
        assert created_doc == "D101"

        rq = client.post("/api/query", json={
            "question": "What is the current approved release window for Atlas checkout?",
            "viewer_role": "Staff",
            "as_of": "2026-11-02T09:00:00+05:30",
        })
        assert rq.status_code == 200
        body = rq.json()
        assert body["refused"] is False
        assert "Wednesday 11:00" in body["answer"]
        assert created_doc in [c["id"] for c in body["citations"]]
        assert body["superseded_note"] and "D003" in body["superseded_note"]
    finally:
        if created_doc:
            with SessionLocal() as db:
                db.execute(
                    text("DELETE FROM chunks WHERE source_table = 'documents' AND source_id = :id"),
                    {"id": created_doc},
                )
                db.execute(text("DELETE FROM documents WHERE doc_id = :id"), {"id": created_doc})
                db.commit()


def test_create_document_validation_errors():
    mgr = {"X-Viewer-Role": "Manager"}
    r_missing_proj = client.post(
        "/api/documents",
        headers=mgr,
        json={"project_id": "P999", "title": "Bad", "body": "Body"},
    )
    assert r_missing_proj.status_code == 404

    r_dup = client.post(
        "/api/documents",
        headers=mgr,
        json={"doc_id": "D001", "project_id": "P001", "title": "Duplicate", "body": "Body"},
    )
    assert r_dup.status_code == 409
