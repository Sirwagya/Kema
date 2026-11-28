from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas import ViewerRole

router = APIRouter(prefix="/api", tags=["graph"])

# FK edges from the TRD: supersedes_doc, source_doc, project_id. SQL edges, not Neo4j.
NODE_QUERIES = {
    "document": "SELECT doc_id AS id, title AS label, status, visibility FROM documents WHERE project_id = :pid AND visibility = ANY(:vis)",
    "message": "SELECT message_id AS id, channel AS label, visibility FROM messages WHERE project_id = :pid AND visibility = ANY(:vis)",
    "task": "SELECT task_id AS id, title AS label, status, visibility FROM tasks WHERE project_id = :pid AND visibility = ANY(:vis)",
    "meeting": "SELECT meeting_id AS id, meeting_id::text AS label, visibility FROM meetings WHERE project_id = :pid AND visibility = ANY(:vis)",
    "person": "SELECT DISTINCT pe.person_id AS id, pe.name AS label, pe.role FROM people pe JOIN documents d ON d.author_id = pe.person_id WHERE d.project_id = :pid AND d.visibility = ANY(:vis)",
}


@router.get("/graph/{project_id}")
def graph(
    project_id: str,
    viewer_role: ViewerRole = Query(...),
    db: Session = Depends(get_db),
) -> dict:
    vis = db.execute(
        text("SELECT allowed_visibility FROM access_rules WHERE viewer_role = :r"), {"r": viewer_role}
    ).scalar() or []
    nodes: list[dict] = []
    for kind, sql in NODE_QUERIES.items():
        for r in db.execute(text(sql), {"pid": project_id, "vis": vis}).mappings():
            nodes.append({"kind": kind, **dict(r)})

    edges = db.execute(
        text("""
            SELECT 'supersedes' AS kind, supersedes_doc AS src, doc_id AS dst FROM documents
              WHERE project_id = :pid AND supersedes_doc IS NOT NULL AND visibility = ANY(:vis)
            UNION ALL
            SELECT 'source_doc', source_doc, task_id FROM tasks
              WHERE project_id = :pid AND source_doc IS NOT NULL AND visibility = ANY(:vis)
            UNION ALL
            SELECT 'author', author_id, doc_id FROM documents
              WHERE project_id = :pid AND author_id IS NOT NULL AND visibility = ANY(:vis)
        """),
        {"pid": project_id, "vis": vis},
    ).mappings()
    return {"nodes": nodes, "edges": [dict(e) for e in edges]}
