"""The core trust model: current, approved, visible, as-of (TRD section 5).

Retrieval proposes, policy disposes: any "current approved X" question resolves
through this policy query, with visibility filtered before anything reaches the LLM.
"""

from datetime import datetime

from sqlalchemy import text
from sqlalchemy.orm import Session

# $1 = viewer_role, $2 = project_id, $3 = as_of (inclusive)
CURRENT_APPROVED_SQL = text("""
WITH allowed AS (
    SELECT unnest(allowed_visibility) AS vis
    FROM access_rules WHERE viewer_role = :viewer_role
),
visible_approved AS (
    SELECT d.* FROM documents d
    WHERE d.project_id = :project_id
      AND d.status = 'Approved'
      AND d.visibility IN (SELECT vis FROM allowed)  -- ACL pre-filter
      AND d.timestamp <= :as_of                      -- as-of clock, inclusive
)
SELECT v.* FROM visible_approved v
WHERE NOT EXISTS (
    SELECT 1 FROM visible_approved s
    WHERE s.supersedes_doc = v.doc_id                -- not superseded as of as_of
)
ORDER BY v.timestamp DESC
""")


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
