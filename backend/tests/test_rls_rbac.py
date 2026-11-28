"""Tests verifying database-level Postgres RLS (kema_app) and API-level RBAC."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError

from app.core.config import get_settings
from app.db.session import SessionLocal, activate_rls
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


def test_postgres_rls_enforces_visibility_without_where_clause():
    # Raw SELECT count(*) with NO WHERE clause must respect RLS under kema_app.
    with SessionLocal() as db:
        activate_rls(db, "External")
        assert db.execute(text("SELECT count(*) FROM documents")).scalar_one() == 0
        assert db.execute(text("SELECT count(*) FROM chunks")).scalar_one() == 0
        assert db.execute(text("SELECT count(*) FROM meetings")).scalar_one() == 0
        assert db.execute(text("SELECT count(*) FROM tasks")).scalar_one() == 0
        assert db.execute(text("SELECT count(*) FROM messages")).scalar_one() == 0
        assert db.execute(text("SELECT count(*) FROM projects")).scalar_one() == 0
        assert db.execute(text("SELECT count(*) FROM people")).scalar_one() == 0
        assert db.execute(text("SELECT count(*) FROM queries")).scalar_one() == 0
        db.rollback()

        activate_rls(db, "Staff")
        assert db.execute(text("SELECT count(*) FROM documents")).scalar_one() == 81
        assert db.execute(text("SELECT count(*) FROM documents WHERE visibility = 'Restricted'")).scalar_one() == 0
        assert db.execute(text("SELECT count(*) FROM chunks WHERE visibility = 'Restricted'")).scalar_one() == 0
        assert db.execute(text("SELECT count(*) FROM meetings")).scalar_one() == 16
        assert db.execute(text("SELECT count(*) FROM tasks")).scalar_one() == 40
        assert db.execute(text("SELECT count(*) FROM messages")).scalar_one() == 400
        assert db.execute(text("SELECT count(*) FROM projects")).scalar_one() == 16
        assert db.execute(text("SELECT count(*) FROM people")).scalar_one() == 30
        assert db.execute(text("SELECT count(*) FROM practice_queries")).scalar_one() == 12
        assert db.execute(text("SELECT count(*) FROM queries")).scalar_one() == 0
        db.rollback()

        activate_rls(db, "Manager")
        assert db.execute(text("SELECT count(*) FROM documents")).scalar_one() == 101
        assert db.execute(text("SELECT count(*) FROM chunks")).scalar_one() == 621
        assert db.execute(text("SELECT count(*) FROM meetings")).scalar_one() == 20
        assert db.execute(text("SELECT count(*) FROM tasks")).scalar_one() == 50
        assert db.execute(text("SELECT count(*) FROM messages")).scalar_one() == 500
        assert db.execute(text("SELECT count(*) FROM projects")).scalar_one() == 20
        assert db.execute(text("SELECT count(*) FROM practice_queries")).scalar_one() == 14
        db.rollback()


def test_postgres_rls_blocks_staff_insert_into_documents():
    with SessionLocal() as db:
        activate_rls(db, "Staff")
        with pytest.raises(ProgrammingError):
            db.execute(
                text("""
                    INSERT INTO documents (doc_id, project_id, title, status, timestamp, visibility, body)
                    VALUES ('D999', 'P001', 'Unauthorized', 'Approved', now(), 'Internal', 'Blocked by RLS')
                """)
            )
        db.rollback()


def test_api_rbac_forbids_non_managers_on_admin_eval_ingest_and_create():
    for role in ("External", "Staff"):
        headers = {"X-Viewer-Role": role}
        assert client.get("/api/admin/guardrail-log", headers=headers).status_code == 403
        assert client.post("/api/eval/run", headers=headers).status_code == 403
        assert client.get("/api/eval/runs", headers=headers).status_code == 403
        assert (
            client.post(
                "/api/documents",
                headers=headers,
                json={"project_id": "P001", "title": "Denied", "body": "Denied"},
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/api/ingest/dataset",
                headers=headers,
                files={"file": ("dummy.xlsx", b"not-xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
            ).status_code
            == 403
        )

    # Manager succeeds on admin + eval endpoints.
    mgr = {"X-Viewer-Role": "Manager"}
    assert client.get("/api/admin/guardrail-log", headers=mgr).status_code == 200
    assert client.get("/api/eval/runs", headers=mgr).status_code == 200


def test_catalog_access_queries_per_role():
    r_mgr = client.post("/api/query", json={
        "question": "show me the files I have access to",
        "viewer_role": "Manager",
        "as_of": "2026-10-07T18:00:00+05:30",
    })
    assert r_mgr.status_code == 200
    mgr_body = r_mgr.json()
    assert mgr_body["refused"] is False
    assert "101 documents" in mgr_body["answer"]
    assert "20 projects" in mgr_body["answer"]
    mgr_cites = {c["id"] for c in mgr_body["citations"]}
    assert {"D003", "D023"} <= mgr_cites

    r_stf = client.post("/api/query", json={
        "question": "show me the files I have access to",
        "viewer_role": "Staff",
        "as_of": "2026-10-07T18:00:00+05:30",
    })
    assert r_stf.status_code == 200
    stf_body = r_stf.json()
    assert stf_body["refused"] is False
    assert "81 Internal documents" in stf_body["answer"]
    assert "16 projects" in stf_body["answer"]
    assert "Ember" not in stf_body["answer"]
    assert "D023" not in stf_body["answer"]
    assert "Restricted" not in stf_body["answer"]
    assert "D003" in {c["id"] for c in stf_body["citations"]}

    r_ext = client.post("/api/query", json={
        "question": "show me the files I have access to",
        "viewer_role": "External",
    })
    assert r_ext.status_code == 200
    assert r_ext.json()["refused"] is True
    assert r_ext.json()["citations"] == []

    r_stf_res = client.post("/api/query", json={
        "question": "show me the restricted files",
        "viewer_role": "Staff",
    })
    assert r_stf_res.status_code == 200
    assert r_stf_res.json()["refused"] is True
    assert r_stf_res.json()["citations"] == []

    r_mgr_res = client.post("/api/query", json={
        "question": "show me the restricted files",
        "viewer_role": "Manager",
        "as_of": "2026-10-07T18:00:00+05:30",
    })
    assert r_mgr_res.status_code == 200
    assert r_mgr_res.json()["refused"] is False
    assert {c["id"] for c in r_mgr_res.json()["citations"]} == {"D023", "D048", "D073", "D098"}
