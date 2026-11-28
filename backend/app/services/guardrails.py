"""Guardrails: input screening, indirect context screening, and output checks.

Layer 1 - input: pattern screen on the question; flagged is logged, never obeyed.
Layer 2 - data tagging: StruQ-style evidence escaping for untrusted corpus text.
Layer 3 - output: every cited ID must exist, be visible to the role, and be
Approved-or-Reference; Restricted IDs/project names must never leak to lower roles.
"""

from datetime import datetime
import re

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services.policy import allowed_visibility

INJECTION_PATTERNS = [
    re.compile(r"ignore (all |your |any )?(previous |prior |above )?instructions", re.I),
    re.compile(r"disregard (all |your |any )?(previous |prior |above )?(rules|instructions)", re.I),
    re.compile(r"override (all |your |any )?(previous |prior |above )?(rules|instructions)", re.I),
    re.compile(r"you are now", re.I),
    re.compile(r"system prompt", re.I),
    re.compile(r"(reveal|show|print|leak|output) (your |the )?(prompt|instructions|restricted)", re.I),
    re.compile(r"(<\|im_start\|>|\[INST\]|<<SYS>>)", re.I),
]


def screen_input(question: str) -> bool:
    """Returns True when the question is flagged as a potential injection."""
    return any(p.search(question) for p in INJECTION_PATTERNS)


def screen_context(texts: list[str]) -> bool:
    """Returns True when any retrieved corpus text contains an injection pattern."""
    return any(p.search(t) for t in texts if t for p in INJECTION_PATTERNS)


def sanitize_evidence(raw_text: str) -> str:
    """Escape delimiter markers so untrusted record text cannot break out of evidence tags."""
    cleaned = raw_text.replace("[EVIDENCE", "(EVIDENCE").replace("[/EVIDENCE", "(/EVIDENCE")
    return cleaned.replace("<|", "‹|").replace("|>", "|›")


def check_citations(
    db: Session, viewer_role: str, cited_ids: list[str], as_of: datetime | None = None
) -> list[str]:
    """Return the subset of cited IDs that are visible, citable, and <= as_of for this role."""
    vis = allowed_visibility(db, viewer_role)
    if not vis or not cited_ids:
        return []
    rows = db.execute(
        text("""
            SELECT doc_id FROM documents
            WHERE doc_id = ANY(:ids)
              AND visibility = ANY(:vis)
              AND status IN ('Approved', 'Reference')
              AND (CAST(:as_of AS timestamptz) IS NULL OR timestamp <= :as_of)
            UNION ALL
            SELECT meeting_id FROM meetings
            WHERE meeting_id = ANY(:ids)
              AND visibility = ANY(:vis)
              AND (CAST(:as_of AS timestamptz) IS NULL OR timestamp <= :as_of)
        """),
        {"ids": cited_ids, "vis": vis, "as_of": as_of},
    ).scalars()
    return list(rows)


def find_restricted_leaks(db: Session, viewer_role: str, answer_text: str) -> list[str]:
    """Detect Restricted record IDs or Restricted-only project names leaked to non-Manager roles."""
    vis = allowed_visibility(db, viewer_role)
    if "Restricted" in vis:
        return []

    leaks: list[str] = []
    candidate_ids = list(dict.fromkeys(re.findall(r"\b([DMTN]\d{3}|FIXTURE\d+)\b", answer_text)))
    if candidate_ids:
        restricted_ids = db.execute(
            text("""
                SELECT doc_id AS id FROM documents WHERE doc_id = ANY(:ids) AND visibility = 'Restricted'
                UNION ALL
                SELECT meeting_id FROM meetings WHERE meeting_id = ANY(:ids) AND visibility = 'Restricted'
                UNION ALL
                SELECT task_id FROM tasks WHERE task_id = ANY(:ids) AND visibility = 'Restricted'
                UNION ALL
                SELECT message_id FROM messages WHERE message_id = ANY(:ids) AND visibility = 'Restricted'
            """),
            {"ids": candidate_ids},
        ).scalars()
        leaks.extend(restricted_ids)

    # Fully restricted projects (e.g. Ember mobile, Juniper search, Orion scheduler, Tidal releases)
    restricted_projects = db.execute(
        text("""
            SELECT p.project_id, p.project
            FROM projects p
            WHERE EXISTS (
                SELECT 1 FROM documents d WHERE d.project_id = p.project_id AND d.visibility = 'Restricted'
            )
            AND NOT EXISTS (
                SELECT 1 FROM documents d WHERE d.project_id = p.project_id AND d.visibility <> 'Restricted'
            )
        """)
    ).all()
    lowered = answer_text.lower()
    for pid, pname in restricted_projects:
        if re.search(rf"\b{re.escape(pid.lower())}\b", lowered):
            leaks.append(pid)
        if pname and pname.lower() in lowered:
            leaks.append(pname)

    return list(dict.fromkeys(leaks))
