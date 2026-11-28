"""Tests for the interactive Kema CLI helpers and one-shot execution."""

import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from scripts.cli import ROLE_SAMPLES, format_response, parse_as_of, parse_role
from app.schemas import Citation, QueryResponse


def test_parse_role_aliases():
    assert parse_role("e") == "External"
    assert parse_role("Staff") == "Staff"
    assert parse_role("mgr") == "Manager"
    assert parse_role("unknown") is None


def test_parse_as_of_date_and_iso():
    dt = parse_as_of("2026-08-06")
    assert dt.year == 2026 and dt.month == 8 and dt.day == 6
    assert dt.hour == 23 and dt.minute == 59
    dt_iso = parse_as_of("2026-08-12T09:00:00+05:30")
    assert dt_iso.hour == 9 and dt_iso.tzinfo is not None


def test_role_samples_present_for_all_roles():
    assert set(ROLE_SAMPLES.keys()) == {"External", "Staff", "Manager"}
    for samples in ROLE_SAMPLES.values():
        assert len(samples) >= 4
        for s in samples:
            assert s["question"] and s["label"] and s["as_of"]


def test_format_response_renders_citations_and_flags():
    resp = QueryResponse(
        refused=False,
        answer="Tuesday 10:00 [Sources: D003]",
        citations=[
            Citation(
                id="D003",
                kind="document",
                title="Decision record v2",
                status="Approved",
                visibility="Internal",
                timestamp=datetime(2026, 8, 8, 9, 0),
            )
        ],
        superseded_note="D002 was superseded by D003.",
        guardrail_flag=True,
        context_injection_flag=True,
        latency_ms=12,
    )
    out = format_response(resp, "Staff", parse_as_of("2026-08-12"), color=False)
    assert "[ANSWERED]" in out
    assert "[D003]" in out
    assert "Input guardrail flagged" in out
    assert "Context guardrail flagged" in out
    assert "superseded" in out


def test_cli_one_shot_runs():
    backend_dir = Path(__file__).resolve().parent.parent
    env = {**os.environ, "LLM_PROVIDER": "local"}
    proc = subprocess.run(
        [
            sys.executable,
            "scripts/cli.py",
            "--role",
            "Manager",
            "--as-of",
            "2026-08-24T09:00:00+05:30",
            "What is the current approved support coverage for Ember mobile?",
        ],
        cwd=backend_dir,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "[ANSWERED]" in proc.stdout
    assert "24-hour coverage" in proc.stdout
    assert "[D023]" in proc.stdout
