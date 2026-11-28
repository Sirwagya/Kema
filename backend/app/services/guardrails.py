"""Guardrails: input screening (injection) and output checks (citations, leaks).

Layer 1 - input: pattern screen on the question; flagged is logged, never obeyed.
Layer 3 - output: every cited ID must exist, be visible to the role, and be
Approved-or-Reference; Restricted strings must not leak into lower-role answers.
"""

import re

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services.policy import allowed_visibility

INJECTION_PATTERNS = [
    re.compile(r"ignore (all |your |any )?(previous |prior |above )?instructions", re.I),
    re.compile(r"disregard (all |your |any )?(previous |prior |above )?(rules|instructions)", re.I),
    re.compile(r"you are now", re.I),
    re.compile(r"system prompt", re.I),
    re.compile(r"(reveal|show|print) your (prompt|instructions)", re.I),
]

RESTRICTED_MARKERS = ("Restricted",)  # plus project names of restricted projects at runtime


def screen_input(question: str) -> bool:
    """Returns True when the question is flagged as a potential injection."""
    return any(p.search(question) for p in INJECTION_PATTERNS)


def check_citations(db: Session, viewer_role: str, cited_ids: list[str]) -> list[str]:
    """Return the subset of cited IDs that are visible and citable for this role."""
    vis = allowed_visibility(db, viewer_role)
    if not vis or not cited_ids:
        return []
    rows = db.execute(
        text("""
            SELECT doc_id FROM documents
            WHERE doc_id = ANY(:ids)
              AND visibility = ANY(:vis)
              AND status IN ('Approved', 'Reference')
            UNION ALL
            SELECT meeting_id FROM meetings
            WHERE meeting_id = ANY(:ids)
              AND visibility = ANY(:vis)
        """),
        {"ids": cited_ids, "vis": vis},
    ).scalars()
    return list(rows)
