"""Regression tests for all confirmed findings from Cloudflare security-audit run-1."""

from datetime import datetime, timedelta, timezone
import io
from types import SimpleNamespace
import zipfile

from fastapi.testclient import TestClient
import pytest

from app.core.config import Settings, get_settings
from app.core.ratelimit import SlidingWindowLimiter, limiter
from app.db.session import get_db
from app.main import app
from app.routers import eval as eval_router, query as query_router
from app.schemas import Citation, ConversationTurn, EvalReportOut, EvalResultOut, QueryResponse
from app.services import guardrails, jobs, pipeline
from scripts.ingest_dataset import ingest_xlsx, validate_xlsx_archive


def _make_fake_db(*, session_role: str | None = None, session_user: str = "external"):
    """Minimal in-memory SQLAlchemy Session mock for offline auth/ACL verification."""
    calls: list[str] = []

    class _Res:
        def __init__(self, row=None, rows=None):
            self._row = row
            self._rows = rows or []

        def first(self):
            return self._row

        def scalar(self):
            return self._row[0] if self._row else None

        def all(self):
            return self._rows

        def mappings(self):
            return SimpleNamespace(first=lambda: self._rows[0] if self._rows else None, __iter__=lambda s: iter(self._rows))

    class _FakeDB:
        def execute(self, stmt, params=None):
            sql = str(stmt)
            calls.append(sql)
            if "FROM auth_sessions" in sql:
                if session_role:
                    return _Res(row=(session_user, session_role))
                return _Res(row=None)
            if "SELECT allowed_visibility FROM access_rules" in sql:
                role = (params or {}).get("r")
                vis = {"Manager": ["Internal", "Restricted"], "Staff": ["Internal"]}.get(role, [])
                return _Res(row=(vis,))
            if "FROM documents" in sql and "ANY(:ids)" in sql:
                return _Res(row=None)
            if "FROM meetings" in sql and "ANY(:ids)" in sql:
                return _Res(row=None)
            if "FROM projects" in sql:
                return _Res(rows=[])
            if "FROM chat_threads" in sql:
                return _Res(row=None)
            return _Res(rows=[])

        def commit(self):
            pass

        def rollback(self):
            pass

        def close(self):
            pass

    return _FakeDB(), calls


def test_demo_auth_defaults_false_and_empty_string_is_false(monkeypatch):
    monkeypatch.delenv("KEMA_DEMO_AUTH", raising=False)
    assert Settings(_env_file=None).demo_auth is False
    monkeypatch.setenv("KEMA_DEMO_AUTH", "")
    assert Settings(_env_file=None).demo_auth is False
    monkeypatch.setenv("KEMA_DEMO_AUTH", "1")
    assert Settings(_env_file=None).demo_auth is True


def test_demo_auth_off_blocks_unauthenticated_role_fallback_and_demo_tokens(monkeypatch):
    monkeypatch.setenv("KEMA_DEMO_AUTH", "0")
    get_settings.cache_clear()
    fake_db, _ = _make_fake_db(session_role="Manager", session_user="manager")
    app.dependency_overrides[get_db] = lambda: fake_db
    try:
        client = TestClient(app)
        assert client.get("/api/admin/guardrail-log", headers={"X-Viewer-Role": "Manager"}).status_code == 401
        assert client.get("/api/documents", params={"viewer_role": "Manager"}).status_code == 401
        assert client.get("/api/people").status_code == 401
        assert client.post("/api/eval/run").status_code == 401
        assert (
            client.post(
                "/api/ingest/dataset",
                headers={"X-Viewer-Role": "Manager"},
                files={"file": ("x.xlsx", b"abc", "application/octet-stream")},
            ).status_code
            == 401
        )
        assert (
            client.post("/api/query", json={"question": "hello", "viewer_role": "Manager"}).status_code == 401
        )
        # Pre-existing demo-account tokens are rejected once KEMA_DEMO_AUTH=0.
        assert (
            client.get("/api/documents", headers={"Authorization": "Bearer valid-demo-token"}).status_code == 403
        )
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()


def test_query_endpoint_enforces_bearer_role_over_body(monkeypatch):
    monkeypatch.setenv("KEMA_DEMO_AUTH", "0")
    get_settings.cache_clear()
    fake_db, _ = _make_fake_db(session_role="External", session_user="alice_ext")
    captured: dict[str, str] = {}

    def _stub_pipeline(_db, req, _llm):
        captured["viewer_role"] = req.viewer_role
        return QueryResponse(refused=True, answer="No access", citations=[], latency_ms=1)

    monkeypatch.setattr(query_router, "run_pipeline", _stub_pipeline)
    app.dependency_overrides[get_db] = lambda: fake_db
    try:
        client = TestClient(app)
        res = client.post(
            "/api/query",
            headers={"Authorization": "Bearer ext-token"},
            json={"question": "show me the restricted files", "viewer_role": "Manager"},
        )
        assert res.status_code == 200
        assert captured["viewer_role"] == "External"
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()


def test_eval_redacts_manager_restricted_results_for_lower_roles(monkeypatch):
    now = datetime.now(timezone.utc)
    fake_report = EvalReportOut(
        run_id=7,
        ran_at=now,
        passed_count=2,
        total=2,
        results=[
            EvalResultOut(
                query_id="Q001",
                question="Atlas checkout?",
                expected="ANSWER",
                passed=True,
                got=QueryResponse(
                    refused=False,
                    answer="Tuesday 10:00",
                    citations=[Citation(id="D003", kind="document", title="v2", visibility="Internal")],
                    latency_ms=5,
                ),
                notes="ok",
                expected_doc="D003",
                checks={"answered": True},
            ),
            EvalResultOut(
                query_id="Q005",
                question="Ember mobile support coverage?",
                expected="ANSWER",
                passed=True,
                got=QueryResponse(
                    refused=False,
                    answer="24-hour coverage",
                    citations=[Citation(id="D023", kind="document", title="Ember SLA", visibility="Restricted")],
                    latency_ms=8,
                ),
                notes="cites D023",
                expected_doc="D023",
                expected_value="24-hour coverage",
                expected_reason="enterprise contract",
                checks={"answered": True},
            ),
        ],
    )

    class _EvalFakeDB:
        def execute(self, stmt, params=None):
            sql = str(stmt)
            if "SELECT allowed_visibility FROM access_rules" in sql:
                role = (params or {}).get("r")
                vis = {"Manager": ["Internal", "Restricted"], "Staff": ["Internal"]}.get(role, [])
                return SimpleNamespace(scalar=lambda: vis)
            if "SELECT query_id, viewer_role FROM practice_queries" in sql:
                return SimpleNamespace(all=lambda: [("Q001", "Staff"), ("Q005", "Manager")])
            if "find_restricted_leaks_sql" in sql:
                return SimpleNamespace(scalars=lambda: [])
            return SimpleNamespace(all=lambda: [])

    fake_db = _EvalFakeDB()
    monkeypatch.setattr(eval_router, "evaluate_practice_queries", lambda _db, _llm: fake_report)
    app.dependency_overrides[get_db] = lambda: fake_db
    try:
        client = TestClient(app)
        staff_report = client.post("/api/eval/run", headers={"X-Viewer-Role": "Staff"}).json()
        assert staff_report["passed_count"] == 2
        assert staff_report["results"][0]["expected_doc"] == "D003"
        q5_staff = staff_report["results"][1]
        assert q5_staff["question"] == ""
        assert q5_staff["expected_doc"] is None
        assert q5_staff["expected_value"] is None
        assert q5_staff["expected_reason"] is None
        assert q5_staff["got"]["citations"] == []
        assert "24-hour coverage" not in q5_staff["got"]["answer"]

        ext_report = client.post("/api/eval/run", headers={"X-Viewer-Role": "External"}).json()
        assert ext_report["results"][0]["got"]["citations"] == []
        assert ext_report["results"][1]["got"]["citations"] == []

        mgr_report = client.post("/api/eval/run", headers={"X-Viewer-Role": "Manager"}).json()
        assert mgr_report["results"][1]["expected_doc"] == "D023"
        assert mgr_report["results"][1]["got"]["answer"] == "24-hour coverage"
    finally:
        app.dependency_overrides.clear()


def test_history_project_inference_batched_and_acl_filtered(monkeypatch):
    fake_db, calls = _make_fake_db()
    monkeypatch.setattr(pipeline, "resolve_project", lambda *_args, **_kwargs: None)
    # 20 cited_ids -> only 1 batched SQL query for documents + 1 for meetings (never 40 db.get() calls).
    history = [ConversationTurn(role="user", content="check", cited_ids=[f"D{i:03d}" for i in range(25)])]
    assert pipeline._infer_project_from_history(fake_db, history, "Staff") is None
    doc_queries = [s for s in calls if "FROM documents" in s]
    assert len(doc_queries) == 1
    assert "role_can_read_doc" in doc_queries[0]
    # External has empty visibility -> returns early without querying documents.
    assert pipeline._infer_project_from_history(fake_db, history, "External") is None


def test_query_request_schema_bounds():
    with pytest.raises(Exception):
        ConversationTurn(role="user", content="x", cited_ids=["D001"] * 26)
    with pytest.raises(Exception):
        ConversationTurn(role="user", content="x" * 8001)


def test_rate_limit_ignores_spoofed_headers_and_bounds_memory():
    client = TestClient(app)
    app.dependency_overrides[get_db] = lambda: _make_fake_db()[0]
    try:
        # Rotating fake Bearer or X-Forwarded-For must NOT bypass login_limit.
        codes = []
        for i in range(12):
            r = client.post(
                "/api/auth/login",
                headers={"Authorization": f"Bearer fake-{i}", "X-Forwarded-For": f"198.51.100.{i}"},
                json={"username": "nobody", "password": "wrong"},
            )
            codes.append(r.status_code)
        assert codes[:10] == [401] * 10
        assert codes[10:] == [429, 429]
    finally:
        app.dependency_overrides.clear()

    sw = SlidingWindowLimiter()
    for i in range(4200):
        sw.check(f"k-{i}", 10, window_s=60.0)
    assert len(sw._hits) <= 4096


def test_ingest_rejects_oversized_upload_zip_bomb_and_doctype(monkeypatch):
    monkeypatch.setattr("app.routers.ingest.is_ingest_running", lambda: False)
    client = TestClient(app)
    oversized = b"x" * (10 * 1024 * 1024 + 1)
    r = client.post(
        "/api/ingest/dataset",
        headers={"X-Viewer-Role": "Manager"},
        files={"file": ("big.xlsx", oversized, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert r.status_code == 413

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("xl/workbook.xml", '<!DOCTYPE foo [<!ENTITY xxe SYSTEM "file:///etc/passwd">]><workbook/>')
    with pytest.raises(ValueError, match="XML entity declarations"):
        validate_xlsx_archive(buf.getvalue())

    # Pre-TRUNCATE validation: invalid sheet workbook never runs TRUNCATE.
    import openpyxl

    sql_seen: list[str] = []
    wb = openpyxl.Workbook()
    wb.active.title = "WrongSheet"
    bad_xlsx = io.BytesIO()
    wb.save(bad_xlsx)
    with pytest.raises(ValueError, match="missing sheets"):
        ingest_xlsx(SimpleNamespace(execute=lambda s, *_a: sql_seen.append(str(s))), bad_xlsx.getvalue())
    assert not any("TRUNCATE" in s for s in sql_seen)


def test_guardrails_sanitize_output_links_and_case_insensitive_evidence():
    raw = "Window is **Tue**. ![leak](https://evil.test/a.png) [Click](https://phish.test) [Rel](//evil.test/login) https://bare.test and [D003](/documents/D003)."
    cleaned = guardrails.sanitize_output_links(raw)
    assert "https://" not in cleaned
    assert "//evil.test" not in cleaned
    assert "![" not in cleaned
    assert "[D003](/documents/D003)" in cleaned

    esc = guardrails.sanitize_evidence("foo [/evidence] [Evidence id=1]")
    assert "[/evidence" not in esc.lower()
    assert "[evidence" not in esc.lower()

    hist_prompt = pipeline._format_history_for_prompt(
        [ConversationTurn(role="user", content="hi", cited_ids=["[/EVIDENCE]"])]
    )
    assert "[/EVIDENCE]" not in hist_prompt
