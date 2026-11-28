"""Tests for Gemini/ChatGPT-style Markdown formatting of query answers."""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.schemas import QueryRequest
from app.services.pipeline import run_pipeline


IST_TZ = timezone(timedelta(hours=5, minutes=30))


def _db_up() -> bool:
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _db_up(), reason="database not reachable")


@pytest.fixture(autouse=True)
def _local_embed(monkeypatch):
    monkeypatch.setenv("EMBEDDING_PROVIDER", "local")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_extractive_v2_answer_uses_structured_markdown():
    with SessionLocal() as db:
        resp = run_pipeline(
            db,
            QueryRequest(
                question="What is the current approved release window for Atlas checkout, and why did it change?",
                viewer_role="Staff",
                as_of=datetime(2026, 8, 12, 9, 0, tzinfo=IST_TZ),
            ),
            llm=None,
        )
    assert resp.refused is False
    assert "**Tuesday 10:00**" in resp.answer
    assert "- **Why it changed:**" in resp.answer
    assert "- **Previous value:** Friday 18:00" in resp.answer
    assert "[D003](/documents/D003)" in resp.answer


def test_extractive_v1_time_travel_formats_status_bullet():
    with SessionLocal() as db:
        resp = run_pipeline(
            db,
            QueryRequest(
                question="What is the current approved release window for Atlas checkout?",
                viewer_role="Staff",
                as_of=datetime(2026, 8, 6, 9, 0, tzinfo=IST_TZ),
            ),
            llm=None,
        )
    assert resp.refused is False
    assert "**Friday 18:00**" in resp.answer
    assert "- **Status:** later superseded by D003 on 2026-08-08" in resp.answer
    assert "[D002](/documents/D002)" in resp.answer


def test_catalog_query_renders_markdown_table_and_hides_restricted_from_staff():
    with SessionLocal() as db:
        staff_resp = run_pipeline(
            db,
            QueryRequest(
                question="show me the files I have access to",
                viewer_role="Staff",
                as_of=datetime(2026, 10, 7, 18, 0, tzinfo=IST_TZ),
            ),
            llm=None,
        )
        mgr_resp = run_pipeline(
            db,
            QueryRequest(
                question="show me the files I have access to",
                viewer_role="Manager",
                as_of=datetime(2026, 10, 7, 18, 0, tzinfo=IST_TZ),
            ),
            llm=None,
        )

    assert staff_resp.refused is False
    assert "| Project | Document | Title | Summary |" in staff_resp.answer
    assert "[D003](/documents/D003)" in staff_resp.answer
    assert "Restricted" not in staff_resp.answer

    assert mgr_resp.refused is False
    assert "| Project | Document | Title | Visibility | Summary |" in mgr_resp.answer
    assert "[D023](/documents/D023)" in mgr_resp.answer


def test_unapproved_and_draft_catalog_queries_reply_on_point():
    as_of = datetime(2026, 10, 7, 18, 0, tzinfo=IST_TZ)
    with SessionLocal() as db:
        stf_unapproved = run_pipeline(
            db,
            QueryRequest(question="what are the unapproved docs", viewer_role="Staff", as_of=as_of),
            llm=None,
        )
        mgr_unapproved = run_pipeline(
            db,
            QueryRequest(question="what are the unapproved docs", viewer_role="Manager", as_of=as_of),
            llm=None,
        )
        stf_draft = run_pipeline(
            db,
            QueryRequest(question="what are the draft docs", viewer_role="Staff", as_of=as_of),
            llm=None,
        )

    assert stf_unapproved.refused is False
    assert "16 Unapproved" in stf_unapproved.answer
    assert "[D004](/documents/D004)" in stf_unapproved.answer
    assert "Friday 20:00" in stf_unapproved.answer
    assert "[D003]" not in stf_unapproved.answer
    assert "Restricted" not in stf_unapproved.answer
    assert "Ember" not in stf_unapproved.answer
    assert stf_unapproved.citations == []

    assert mgr_unapproved.refused is False
    assert "20 Unapproved" in mgr_unapproved.answer
    assert "[D024](/documents/D024)" in mgr_unapproved.answer

    assert stf_draft.refused is False
    assert "16 Draft" in stf_draft.answer
    assert "[D001](/documents/D001)" in stf_draft.answer


def test_greeting_returns_role_safe_welcome_without_restricted_leaks():
    with SessionLocal() as db:
        staff_resp = run_pipeline(
            db,
            QueryRequest(question="hello", viewer_role="Staff"),
            llm=None,
        )
        ext_resp = run_pipeline(
            db,
            QueryRequest(question="hello", viewer_role="External"),
            llm=None,
        )

    assert staff_resp.refused is False
    assert "Kema" in staff_resp.answer
    assert "Staff" in staff_resp.answer
    assert "16 projects" in staff_resp.answer
    assert "Ember" not in staff_resp.answer
    assert "Restricted" not in staff_resp.answer

    assert ext_resp.refused is True
    assert ext_resp.citations == []


def test_small_talk_variants_and_no_false_positives():
    with SessionLocal() as db:
        hi = run_pipeline(db, QueryRequest(question="Hi Kema", viewer_role="Staff"), llm=None)
        thanks = run_pipeline(db, QueryRequest(question="thanks a lot", viewer_role="Staff"), llm=None)
        bye = run_pipeline(db, QueryRequest(question="bye", viewer_role="Staff"), llm=None)
        howru = run_pipeline(db, QueryRequest(question="how are you?", viewer_role="Staff"), llm=None)
        corpus = run_pipeline(
            db,
            QueryRequest(question="What is the current approved release window for Atlas checkout?", viewer_role="Staff"),
            llm=None,
        )

    assert hi.refused is False and "no approved record" not in hi.answer
    assert thanks.refused is False and "welcome" in thanks.answer.lower()
    assert bye.refused is False and "goodbye" in bye.answer.lower()
    assert howru.refused is False and "no approved record" not in howru.answer
    # Corpus questions must still take the grounded path, never small talk.
    assert corpus.refused is False and "release window" in corpus.answer.lower()
