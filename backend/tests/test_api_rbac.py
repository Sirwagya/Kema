"""API-level RBAC tests: role predicates in SQL, Manager-only endpoints.

(Postgres RLS was removed in favor of the TRD's application-level SQL
predicates; see schema.sql and the routers' role_can_read_doc usage.)
"""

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


def test_api_rbac_forbids_non_managers_on_admin_and_ingest():
    for role in ("External", "Staff"):
        headers = {"X-Viewer-Role": role}
        assert client.get("/api/admin/guardrail-log", headers=headers).status_code == 403
        assert (
            client.post(
                "/api/ingest/dataset",
                headers=headers,
                files={"file": ("dummy.xlsx", b"not-xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
            ).status_code
            == 403
        )

    # Manager succeeds on admin endpoints; eval is open to every role (Q6:
    # a judge must never hit a role wall on the eval dashboard).
    mgr = {"X-Viewer-Role": "Manager"}
    assert client.get("/api/admin/guardrail-log", headers=mgr).status_code == 200
    for role in ("External", "Staff", "Manager"):
        assert client.get("/api/eval/runs", headers={"X-Viewer-Role": role}).status_code == 200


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


def test_document_edit_is_manager_only_and_rechunks():
    from app.main import apply_schema

    apply_schema()  # TestClient without a context manager skips the startup hook
    with SessionLocal() as db:
        row = db.execute(text("SELECT doc_id, title, body, status, visibility FROM documents ORDER BY doc_id LIMIT 1")).mappings().first()
    if row is None:
        pytest.skip("no documents seeded")
    doc_id = row["doc_id"]
    url = f"/api/documents/{doc_id}"
    for role in ("External", "Staff"):
        r = client.patch(url, json={"title": "x"}, headers={"X-Viewer-Role": role})
        assert r.status_code == 403
    assert client.patch(url, json={}, headers={"X-Viewer-Role": "Manager"}).status_code == 422
    assert client.patch("/api/documents/NOPE", json={"title": "x"}, headers={"X-Viewer-Role": "Manager"}).status_code == 404
    try:
        r = client.patch(
            url,
            json={"title": "Edited title", "body": "zzqx unique edited body", "visibility": "Restricted"},
            headers={"X-Viewer-Role": "Manager"},
        )
        assert r.status_code == 200
        assert r.json()["title"] == "Edited title"
        with SessionLocal() as db:
            chunks = db.execute(
                text("SELECT body, visibility FROM chunks WHERE source_table='documents' AND source_id=:d"), {"d": doc_id}
            ).all()
        assert [c.body for c in chunks] == ["zzqx unique edited body"]
        assert {c.visibility for c in chunks} == {"Restricted"}
        audit = client.get(f"/api/documents/{doc_id}/audit", headers={"X-Viewer-Role": "Manager"}).json()
        assert audit[0]["changes"]["visibility"]["to"] == "Restricted"
        assert "from_chars" in audit[0]["changes"]["body"]
        assert client.get(f"/api/documents/{doc_id}/audit", headers={"X-Viewer-Role": "Staff"}).status_code == 403
        assert client.get("/api/admin/document-audit", headers={"X-Viewer-Role": "Staff"}).status_code == 403
        # Staff can no longer read it.
        assert client.get(url, headers={"X-Viewer-Role": "Staff"}).status_code == 404
    finally:
        client.patch(
            url,
            json={"title": row["title"], "body": row["body"] or " ", "status": row["status"], "visibility": row["visibility"]},
            headers={"X-Viewer-Role": "Manager"},
        )
        with SessionLocal() as db:
            db.execute(text("DELETE FROM document_audit WHERE doc_id = :d"), {"d": doc_id})
            db.commit()


def test_admin_analytics_manager_only():
    for role in ("External", "Staff"):
        assert client.get("/api/admin/analytics", headers={"X-Viewer-Role": role}).status_code == 403
    r = client.get("/api/admin/analytics", headers={"X-Viewer-Role": "Manager"})
    assert r.status_code == 200
    body = r.json()
    assert body["total_queries"] >= body["last_24h"] >= 0
    assert 0 <= body["refusal_rate"] <= 1
