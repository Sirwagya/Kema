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


_EVIDENCE_TAG_RE = re.compile(r"\[(/?)evidence", re.I)
_MD_IMAGE_RE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_MD_UNSAFE_LINK_RE = re.compile(
    r"\[([^\]]+)\]\(\s*(?:https?:|//|javascript:|data:|vbscript:)[^)]*\)",
    re.I,
)
_BARE_URL_RE = re.compile(r"https?://[^\s<>)\]]+", re.I)


def sanitize_evidence(raw_text: str) -> str:
    """Escape delimiter markers so untrusted record text cannot break out of evidence tags."""
    cleaned = _EVIDENCE_TAG_RE.sub(lambda m: f"({m.group(1)}EVIDENCE", raw_text)
    return cleaned.replace("<|", "‹|").replace("|>", "|›")


def sanitize_output_links(answer_text: str) -> str:
    """Strip remote images, external/executable Markdown links, and bare external URLs."""
    text_out = _MD_IMAGE_RE.sub("[image omitted]", answer_text)
    text_out = _MD_UNSAFE_LINK_RE.sub(r"\1", text_out)
    text_out = _BARE_URL_RE.sub("[external URL omitted]", text_out)
    return text_out


def check_citations(
    db: Session, viewer_role: str, cited_ids: list[str], as_of: datetime | None = None
) -> list[str]:
    """Return the subset of cited IDs that are visible/granted, citable, and <= as_of for this role."""
    if not cited_ids:
        return []
    vis = allowed_visibility(db, viewer_role)
    rows = db.execute(
        text("""
            SELECT doc_id FROM documents
            WHERE doc_id = ANY(:ids)
              AND role_can_read_doc(:role, doc_id, visibility)
              AND status IN ('Approved', 'Reference')
              AND (CAST(:as_of AS timestamptz) IS NULL OR timestamp <= :as_of)
            UNION ALL
            SELECT meeting_id FROM meetings
            WHERE meeting_id = ANY(:ids)
              AND visibility = ANY(:vis)
              AND (CAST(:as_of AS timestamptz) IS NULL OR timestamp <= :as_of)
        """),
        {"ids": cited_ids, "role": viewer_role, "vis": vis, "as_of": as_of},
    ).scalars()
    return list(rows)


def find_restricted_leaks(db: Session, viewer_role: str, answer_text: str) -> list[str]:
    """Detect Restricted record IDs or Restricted-only project names leaked to non-Manager roles."""
    candidate_ids = list(
        dict.fromkeys(c.upper() for c in re.findall(r"\b([DMTN]\d{3}|FIXTURE\d+)\b", answer_text, re.I))
    )
    rows = db.execute(
        text("SELECT unnest(find_restricted_leaks_sql(:role, :ids, :low))"),
        {"role": viewer_role, "ids": candidate_ids, "low": answer_text.lower()},
    ).scalars()
    return list(dict.fromkeys(rows))
