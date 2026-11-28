"""Hybrid retrieval over chunks: pgvector similarity + tsvector match + Step 6 rerank.

The ACL predicate (visibility IN allowed set, ts <= as_of) is applied in SQL
before any result leaves this module.
"""

import re
from datetime import datetime

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services.policy import allowed_visibility, has_any_corpus_access

_STOPWORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "by", "did", "do", "does",
    "for", "from", "how", "in", "is", "it", "of", "on", "or", "that", "the",
    "this", "to", "was", "what", "when", "where", "which", "who", "why", "with",
})

# Trust tiers per TRD section 1 Step 6:
# current Approved -> Meetings -> Reference -> Messages -> superseded -> Draft/Unapproved
TIER_LABELS = {
    0: "Approved (current)",
    1: "Meeting",
    2: "Reference (historical)",
    3: "Message (context only)",
    4: "Approved (superseded — stale)",
    5: "Not approved — do not serve as fact",
}


def _build_or_tsquery(query_text: str) -> str:
    """Build an OR-joined tsquery string so natural-language questions match partially."""
    tokens = [t for t in re.findall(r"[a-z0-9]+", query_text.lower()) if len(t) >= 2 and t not in _STOPWORDS]
    if not tokens:
        tokens = [t for t in re.findall(r"[a-z0-9]+", query_text.lower()) if t]
    # Deduplicate while preserving order; limit to avoid huge queries.
    unique = list(dict.fromkeys(tokens))[:16]
    return " | ".join(unique)


def hybrid_search(
    db: Session,
    viewer_role: str,
    project_id: str | None,
    as_of: datetime,
    query_embedding: list[float],
    query_text: str,
    limit: int = 20,
) -> list[dict]:
    vis = allowed_visibility(db, viewer_role)
    if not vis and not has_any_corpus_access(db, viewer_role):
        return []
    or_query = _build_or_tsquery(query_text)
    rows = db.execute(
        text("""
            WITH tsq AS (
                SELECT CASE
                    WHEN :or_q = '' THEN plainto_tsquery('english', :qtext)
                    ELSE to_tsquery('english', :or_q)
                END AS q
            ),
            superseded AS (
                SELECT DISTINCT supersedes_doc AS doc_id FROM documents
                WHERE supersedes_doc IS NOT NULL
                  AND status = 'Approved'
                  AND role_can_read_doc(:role, doc_id, visibility)
                  AND timestamp <= :as_of
            )
            SELECT c.chunk_id, c.source_table, c.source_id, c.project_id,
                   c.visibility, c.ts, c.body,
                   d.status AS doc_status,
                   d.title AS doc_title,
                   d.supersedes_doc AS supersedes_doc,
                   (c.embedding <=> CAST(:emb AS vector)) AS vector_distance,
                   ts_rank(c.tsv, tsq.q) AS text_rank,
                   (0.7 * (c.embedding <=> CAST(:emb AS vector))
                    - 0.3 * ts_rank(c.tsv, tsq.q)
                    - CASE
                        WHEN c.source_table = 'documents' AND d.status = 'Approved'
                             AND c.source_id NOT IN (SELECT doc_id FROM superseded) THEN 0.25
                        WHEN c.source_table = 'meetings' THEN 0.10
                        ELSE 0.0
                      END) AS hybrid_score
            FROM chunks c
            CROSS JOIN tsq
            LEFT JOIN documents d
              ON c.source_table = 'documents' AND c.source_id = d.doc_id
            WHERE (c.visibility = ANY(:vis) OR (c.source_table = 'documents' AND role_can_read_doc(:role, c.source_id, c.visibility)))
              AND (CAST(:project_id AS text) IS NULL OR c.project_id = :project_id)
              AND (c.ts IS NULL OR c.ts <= :as_of)
            ORDER BY hybrid_score ASC
            LIMIT :limit
        """),
        {
            "emb": query_embedding,
            "qtext": query_text,
            "or_q": or_query,
            "vis": vis,
            "role": viewer_role,
            "project_id": project_id,
            "as_of": as_of,
            "limit": limit,
        },
    ).mappings()
    return [dict(r) for r in rows]


def rerank_chunks(
    db: Session,
    viewer_role: str,
    as_of: datetime,
    chunks: list[dict],
) -> list[dict]:
    """Step 6 rerank: current Approved first, then Meetings, then Reference, then Messages,
    with superseded and Draft/Unapproved tagged explicitly as stale / not approved."""
    if not chunks:
        return []
    superseded_ids = set(
        db.execute(
            text("""
                SELECT DISTINCT supersedes_doc FROM documents
                WHERE supersedes_doc IS NOT NULL
                  AND status = 'Approved'
                  AND role_can_read_doc(:role, doc_id, visibility)
                  AND timestamp <= :as_of
            """),
            {"role": viewer_role, "as_of": as_of},
        ).scalars()
    )

    ranked: list[dict] = []
    for c in chunks:
        item = dict(c)
        src = item.get("source_table")
        status = item.get("doc_status")
        sid = item.get("source_id")
        if src == "documents":
            if status == "Approved":
                tier = 4 if sid in superseded_ids else 0
            elif status == "Reference":
                tier = 2
            else:  # Draft | Unapproved
                tier = 5
        elif src == "meetings":
            tier = 1
        else:  # messages
            tier = 3
        item["trust_tier"] = tier
        item["trust_label"] = TIER_LABELS[tier]
        ranked.append(item)

    ranked.sort(key=lambda r: (r["trust_tier"], r.get("hybrid_score", 0.0)))
    return ranked
