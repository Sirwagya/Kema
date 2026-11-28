"""End-to-end tests for in-chat permission requests and Admin document access control."""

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


def test_in_chat_permission_request_approval_and_revoke_lifecycle():
    request_ids: list[str] = []
    try:
        # 1. Staff asks about Restricted Ember mobile -> refused with can_request_access=True, zero leak.
        r_refused = client.post(
            "/api/query",
            json={
                "question": "What is the current approved support coverage for Ember mobile?",
                "viewer_role": "Staff",
                "as_of": "2026-08-24T09:00:00+05:30",
            },
        )
        assert r_refused.status_code == 200
        b_ref = r_refused.json()
        assert b_ref["refused"] is True
        assert b_ref["can_request_access"] is True
        assert "Ember" not in b_ref["answer"]
        assert "D023" not in b_ref["answer"]

        # 2. Staff submits permission request directly via chat -> routed cleanly without leaking target doc.
        r_chat_req = client.post(
            "/api/query",
            json={
                "question": "Can I request permission to access Ember mobile for Q3 planning?",
                "viewer_role": "Staff",
            },
        )
        assert r_chat_req.status_code == 200
        b_req = r_chat_req.json()
        assert b_req["refused"] is False
        req_id = b_req["access_request_id"]
        assert req_id and req_id.startswith("AR-")
        request_ids.append(req_id)
        assert "Pending" in b_req["answer"]
        assert "D023" not in b_req["answer"]

        # Employee list endpoint also redacts target doc while Pending.
        my_reqs = client.get("/api/access-requests", params={"viewer_role": "Staff"})
        assert my_reqs.status_code == 200
        mine = next(x for x in my_reqs.json() if x["request_id"] == req_id)
        assert mine["status"] == "Pending"
        assert mine["granted_doc_id"] is None

        # 3. Non-Manager cannot access Admin endpoints (403).
        assert client.get("/api/admin/access-requests", headers={"X-Viewer-Role": "Staff"}).status_code == 403

        # 4. Manager inspects request -> resolved to D023 / P005 / owner U005, then approves it.
        admin_reqs = client.get("/api/admin/access-requests", headers={"X-Viewer-Role": "Manager"})
        assert admin_reqs.status_code == 200
        admin_item = next(x for x in admin_reqs.json() if x["request_id"] == req_id)
        assert admin_item["target_doc_id"] == "D023"
        assert admin_item["target_project_id"] == "P005"
        assert admin_item["approver_person_id"] == "U005"

        decided = client.post(
            f"/api/admin/access-requests/{req_id}/decide",
            headers={"X-Viewer-Role": "Manager"},
            json={"action": "approve", "decision_note": "Approved for Q3 planning"},
        )
        assert decided.status_code == 200
        assert decided.json()["status"] == "Approved"

        # 5. Staff now has read access to D023 via chat, /api/documents/D023, and unlocked list.
        r_unlocked = client.post(
            "/api/query",
            json={
                "question": "What is the current approved support coverage for Ember mobile?",
                "viewer_role": "Staff",
                "as_of": "2026-08-24T09:00:00+05:30",
            },
        )
        assert r_unlocked.status_code == 200
        b_unl = r_unlocked.json()
        assert b_unl["refused"] is False
        assert "24-hour coverage" in b_unl["answer"]
        assert "D023" in [c["id"] for c in b_unl["citations"]]

        assert client.get("/api/documents/D023", params={"viewer_role": "Staff"}).status_code == 200
        # External STILL cannot access D023!
        assert client.get("/api/documents/D023", params={"viewer_role": "External"}).status_code == 404

        # 6. Manager revokes the grant -> Staff immediately loses access again.
        revoked = client.post(
            f"/api/admin/access-requests/{req_id}/decide",
            headers={"X-Viewer-Role": "Manager"},
            json={"action": "revoke"},
        )
        assert revoked.status_code == 200
        assert revoked.json()["status"] == "Revoked"
        assert client.get("/api/documents/D023", params={"viewer_role": "Staff"}).status_code == 404
    finally:
        with SessionLocal() as db:
            db.execute(text("DELETE FROM doc_access_grants WHERE doc_id = 'D023'"))
            if request_ids:
                db.execute(
                    text("DELETE FROM access_requests WHERE request_id = ANY(:ids)"),
                    {"ids": request_ids},
                )
            db.commit()


def test_admin_can_control_document_visibility_directly():
    try:
        # Staff cannot read Restricted D023 initially.
        assert client.get("/api/documents/D023", params={"viewer_role": "Staff"}).status_code == 404

        # Non-Manager cannot mutate document access.
        assert (
            client.patch(
                "/api/admin/documents/D023/access",
                headers={"X-Viewer-Role": "Staff"},
                json={"visibility": "Internal"},
            ).status_code
            == 403
        )

        # Admin lists and switches D023 visibility to Internal -> Staff gains access.
        res_list = client.get(
            "/api/admin/documents-access",
            headers={"X-Viewer-Role": "Manager"},
            params={"q": "D023"},
        )
        assert res_list.status_code == 200
        assert res_list.json()[0]["visibility"] == "Restricted"

        patched = client.patch(
            "/api/admin/documents/D023/access",
            headers={"X-Viewer-Role": "Manager"},
            json={"visibility": "Internal"},
        )
        assert patched.status_code == 200
        assert patched.json()["visibility"] == "Internal"
        assert client.get("/api/documents/D023", params={"viewer_role": "Staff"}).status_code == 200

        # Admin restores Restricted -> Staff loses access immediately.
        restored = client.patch(
            "/api/admin/documents/D023/access",
            headers={"X-Viewer-Role": "Manager"},
            json={"visibility": "Restricted", "grant_roles": []},
        )
        assert restored.status_code == 200
        assert restored.json()["visibility"] == "Restricted"
        assert client.get("/api/documents/D023", params={"viewer_role": "Staff"}).status_code == 404
    finally:
        with SessionLocal() as db:
            db.execute(text("DELETE FROM doc_access_grants WHERE doc_id = 'D023'"))
            db.execute(text("UPDATE documents SET visibility = 'Restricted' WHERE doc_id = 'D023'"))
            db.execute(
                text("UPDATE chunks SET visibility = 'Restricted' WHERE source_table = 'documents' AND source_id = 'D023'")
            )
            db.commit()
