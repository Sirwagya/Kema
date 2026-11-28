"""Hybrid retrieval over chunks: pgvector similarity + tsvector match.

The ACL predicate (visibility IN allowed set, ts <= as_of) is applied in SQL
before any result leaves this module.
"""

from datetime import datetime

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services.policy import allowed_visibility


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
    if not vis:
        return []
    rows = db.execute(
        text("""
            SELECT c.chunk_id, c.source_table, c.source_id, c.project_id,
                   c.visibility, c.ts, c.body,
                   (c.embedding <=> CAST(:emb AS vector)) AS vector_distance,
                   ts_rank(c.tsv, websearch_to_tsquery('english', :qtext)) AS text_rank
            FROM chunks c
            WHERE c.visibility = ANY(:vis)
              AND (CAST(:project_id AS text) IS NULL OR c.project_id = :project_id)
              AND (c.ts IS NULL OR c.ts <= :as_of)
            ORDER BY (0.7 * (c.embedding <=> CAST(:emb AS vector))
                      - 0.3 * ts_rank(c.tsv, websearch_to_tsquery('english', :qtext)))
            LIMIT :limit
        """),
        {
            "emb": query_embedding,
            "qtext": query_text,
            "vis": vis,
            "project_id": project_id,
            "as_of": as_of,
            "limit": limit,
        },
    ).mappings()
    return [dict(r) for r in rows]
