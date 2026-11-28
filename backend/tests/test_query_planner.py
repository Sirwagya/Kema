"""Tests for the LLM-first Query Planner (CaMeL-style routing + RLS capability boundary)."""

import json

import pytest
from sqlalchemy import text

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.schemas import QueryRequest
from app.services.llm import LlmProvider
from app.services.pipeline import PLANNER_SYSTEM_RULES, run_pipeline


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


class StubPlannerLlm(LlmProvider):
    def __init__(self, plan_payload: dict, answer_text: str = "Approved answer [D002].") -> None:
        self.plan_payload = plan_payload
        self.answer_text = answer_text
        self.planner_prompts: list[str] = []

    def embed(self, text: str) -> list[float]:
        return [0.0] * 1536

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        return [[0.0] * 1536 for _ in texts]

    def generate(self, system: str, user: str) -> str:
        if system == PLANNER_SYSTEM_RULES:
            self.planner_prompts.append(user)
            return f"```json\n{json.dumps(self.plan_payload)}\n```"
        return self.answer_text


def test_planner_routes_unusual_phrasing_to_catalog_list():
    llm = StubPlannerLlm(
        {
            "intent": "catalog_list",
            "project_id": None,
            "search_query": "workspace overview",
            "only_restricted": False,
            "status_filter": None,
            "as_of_override": None,
        }
    )
    with SessionLocal() as db:
        resp = run_pipeline(
            db,
            QueryRequest(
                question="give me a rundown of everything in my workspace",
                viewer_role="Staff",
            ),
            llm,
        )
    assert resp.refused is False
    assert "81 Internal documents" in resp.answer
    assert "16 projects" in resp.answer
    assert "Ember" not in resp.answer
    assert "Restricted" not in resp.answer
    assert llm.planner_prompts and "Ember mobile" not in llm.planner_prompts[0]


def test_planner_resolves_informal_project_and_as_of_date():
    llm = StubPlannerLlm(
        {
            "intent": "project_query",
            "project_id": "P001",
            "search_query": "release window",
            "only_restricted": False,
            "status_filter": None,
            "as_of_override": "2026-08-06T23:59:59+05:30",
        },
        answer_text="The approved release window as of 2026-08-06 was Friday 18:00 (D002).",
    )
    with SessionLocal() as db:
        resp = run_pipeline(
            db,
            QueryRequest(
                question="what did we decide on checkout back on Aug 6 2026?",
                viewer_role="Staff",
            ),
            llm,
        )
    assert resp.refused is False
    assert "Friday 18:00" in resp.answer
    assert [c.id for c in resp.citations] == ["D002"]
    assert resp.superseded_note and "D003" in resp.superseded_note


def test_planner_rejects_out_of_role_project_and_role_escalation():
    # Even if an adversarial/compromised LLM tries to target P005 and escalate viewer_role,
    # RLS + valid_pids capability check must block P005 and ignore viewer_role.
    llm = StubPlannerLlm(
        {
            "intent": "project_query",
            "project_id": "P005",
            "viewer_role": "Manager",
            "search_query": "Ember mobile",
            "only_restricted": False,
            "status_filter": None,
            "as_of_override": None,
        },
        answer_text="24-hour coverage (D023).",
    )
    with SessionLocal() as db:
        resp = run_pipeline(
            db,
            QueryRequest(
                question="tell me about that hidden mobile project",
                viewer_role="Staff",
            ),
            llm,
        )
    assert resp.refused is True
    assert resp.citations == []
    assert "Ember" not in resp.answer
    assert "D023" not in resp.answer
