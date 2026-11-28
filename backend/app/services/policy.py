"""The core trust model: current, approved, visible, as-of (TRD section 5).

Retrieval proposes, policy disposes: any "current approved X" question resolves
through this policy query, with visibility filtered before anything reaches the LLM.
"""

from datetime import datetime

from sqlalchemy import text
from sqlalchemy.orm import Session

# Stored policy function defined in app/db/schema.sql (TRD section 5).
CURRENT_APPROVED_SQL = text(
    "SELECT * FROM current_approved_documents(:viewer_role, :project_id, :as_of)"
)


def current_approved_documents(
    db: Session, viewer_role: str, project_id: str, as_of: datetime
) -> list[dict]:
    rows = db.execute(
        CURRENT_APPROVED_SQL,
        {"viewer_role": viewer_role, "project_id": project_id, "as_of": as_of},
    ).mappings()
    return [dict(r) for r in rows]


def allowed_visibility(db: Session, viewer_role: str) -> list[str]:
    row = db.execute(
        text("SELECT allowed_visibility FROM access_rules WHERE viewer_role = :r"),
        {"r": viewer_role},
    ).scalar()
    return list(row) if row else []


def has_any_corpus_access(db: Session, viewer_role: str) -> bool:
    if allowed_visibility(db, viewer_role):
        return True
    found = db.execute(
        text("SELECT 1 FROM doc_access_grants WHERE viewer_role = :r LIMIT 1"),
        {"r": viewer_role},
    ).first()
    return found is not None


def can_read_doc(db: Session, viewer_role: str, doc_id: str, visibility: str | None) -> bool:
    return bool(
        db.execute(
            text("SELECT role_can_read_doc(:r, :d, :v)"),
            {"r": viewer_role, "d": doc_id, "v": visibility or ""},
        ).scalar()
    )


def has_any_visible_records(
    db: Session, viewer_role: str, project_id: str, as_of: datetime
) -> bool:
    """True if this viewer_role can see at least one doc or meeting for the project as of the clock."""
    vis = allowed_visibility(db, viewer_role)
    found = db.execute(
        text("""
            SELECT 1 FROM documents d
            WHERE d.project_id = :pid
              AND role_can_read_doc(:role, d.doc_id, d.visibility)
              AND d.timestamp <= :as_of
            UNION ALL
            SELECT 1 FROM meetings
            WHERE project_id = :pid AND visibility = ANY(:vis) AND timestamp <= :as_of
            LIMIT 1
        """),
        {"pid": project_id, "role": viewer_role, "vis": vis, "as_of": as_of},
    ).first()
    return found is not None


def later_superseding_doc(
    db: Session, viewer_role: str, doc_id: str, as_of: datetime
) -> dict | None:
    """Return the earliest visible Approved successor created after as_of, if any."""
    row = db.execute(
        text("""
            SELECT d.* FROM documents d
            WHERE d.supersedes_doc = :doc_id
              AND d.status = 'Approved'
              AND role_can_read_doc(:role, d.doc_id, d.visibility)
              AND d.timestamp > :as_of
            ORDER BY d.timestamp ASC
            LIMIT 1
        """),
        {"doc_id": doc_id, "role": viewer_role, "as_of": as_of},
    ).mappings().first()
    return dict(row) if row else None
