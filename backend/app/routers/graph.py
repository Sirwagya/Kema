import re

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import get_db, resolve_viewer_role
from app.schemas import ViewerRole

router = APIRouter(prefix="/api", tags=["graph"])

# FK edges from the TRD: supersedes_doc, source_doc, project_id. SQL edges, not Neo4j.
NODE_QUERIES = {
    "document": (
        "SELECT doc_id AS id, title AS label, status, visibility, timestamp, author_id "
        "FROM documents WHERE project_id = :pid AND visibility = ANY(:vis)"
    ),
    "message": (
        "SELECT message_id AS id, channel AS label, visibility, timestamp, author_id "
        "FROM messages WHERE project_id = :pid AND visibility = ANY(:vis)"
    ),
    "task": (
        "SELECT task_id AS id, title AS label, status, visibility, due_date, owner_id, source_doc "
        "FROM tasks WHERE project_id = :pid AND visibility = ANY(:vis)"
    ),
    "meeting": (
        "SELECT meeting_id AS id, meeting_id::text AS label, visibility, timestamp, chair_id, transcript_excerpt "
        "FROM meetings WHERE project_id = :pid AND visibility = ANY(:vis)"
    ),
}


@router.get("/graph/{project_id}")
def graph(
    project_id: str,
    viewer_role: ViewerRole = Depends(resolve_viewer_role),
    db: Session = Depends(get_db),
) -> dict:
    vis = db.execute(
        text("SELECT allowed_visibility FROM access_rules WHERE viewer_role = :r"), {"r": viewer_role}
    ).scalar() or []
    if not vis:
        return {"nodes": [], "edges": []}

    nodes: list[dict] = []
    visible_doc_ids: set[str] = set()
    meeting_rows: list[dict] = []
    entity_ids: list[str] = []

    for kind, sql in NODE_QUERIES.items():
        for r in db.execute(text(sql), {"pid": project_id, "vis": vis}).mappings():
            row = dict(r)
            if kind == "document":
                visible_doc_ids.add(row["id"])
            elif kind == "meeting":
                meeting_rows.append(row)
            entity_ids.append(row["id"])
            nodes.append({"kind": kind, **row})

    # If the role cannot see any records in this project (and isn't Manager),
    # return an empty graph with zero existence hints.
    if not nodes and viewer_role != "Manager":
        return {"nodes": [], "edges": []}

    proj_row = db.execute(
        text("SELECT project_id AS id, project AS label FROM projects WHERE project_id = :pid"),
        {"pid": project_id},
    ).mappings().first()
    if proj_row:
        nodes.insert(0, {"kind": "project", **dict(proj_row)})

    people_rows = db.execute(
        text("""
            SELECT DISTINCT pe.person_id AS id, pe.name AS label, pe.team, pe.role
            FROM people pe
            WHERE pe.person_id IN (
                SELECT author_id FROM documents WHERE project_id = :pid AND visibility = ANY(:vis) AND author_id IS NOT NULL
                UNION
                SELECT owner_id FROM tasks WHERE project_id = :pid AND visibility = ANY(:vis) AND owner_id IS NOT NULL
                UNION
                SELECT chair_id FROM meetings WHERE project_id = :pid AND visibility = ANY(:vis) AND chair_id IS NOT NULL
                UNION
                SELECT author_id FROM messages WHERE project_id = :pid AND visibility = ANY(:vis) AND author_id IS NOT NULL
            )
            ORDER BY pe.person_id
        """),
        {"pid": project_id, "vis": vis},
    ).mappings()
    for p in people_rows:
        nodes.append({"kind": "person", **dict(p)})

    edges = [
        dict(e)
        for e in db.execute(
            text("""
                SELECT 'supersedes' AS kind, supersedes_doc AS src, doc_id AS dst FROM documents
                  WHERE project_id = :pid AND supersedes_doc IS NOT NULL AND visibility = ANY(:vis)
                UNION ALL
                SELECT 'source_doc', source_doc, task_id FROM tasks
                  WHERE project_id = :pid AND source_doc IS NOT NULL AND visibility = ANY(:vis)
                UNION ALL
                SELECT 'author', author_id, doc_id FROM documents
                  WHERE project_id = :pid AND author_id IS NOT NULL AND visibility = ANY(:vis)
                UNION ALL
                SELECT 'owner', owner_id, task_id FROM tasks
                  WHERE project_id = :pid AND owner_id IS NOT NULL AND visibility = ANY(:vis)
                UNION ALL
                SELECT 'chair', chair_id, meeting_id FROM meetings
                  WHERE project_id = :pid AND chair_id IS NOT NULL AND visibility = ANY(:vis)
                UNION ALL
                SELECT 'message_author', author_id, message_id FROM messages
                  WHERE project_id = :pid AND author_id IS NOT NULL AND visibility = ANY(:vis)
            """),
            {"pid": project_id, "vis": vis},
        ).mappings()
    ]

    # Never expose Restricted doc_id references on visible tasks or edges.
    for n in nodes:
        if n.get("kind") == "task" and n.get("source_doc") and n["source_doc"] not in visible_doc_ids:
            n["source_doc"] = None

    edges = [
        e for e in edges
        if not (e["kind"] == "supersedes" and (e["src"] not in visible_doc_ids or e["dst"] not in visible_doc_ids))
        and not (e["kind"] == "source_doc" and e["src"] not in visible_doc_ids)
    ]

    if proj_row:
        for eid in entity_ids:
            edges.append({"kind": "belongs_to", "src": project_id, "dst": eid})

    for m in meeting_rows:
        excerpt = m.get("transcript_excerpt") or ""
        for cited_doc in dict.fromkeys(re.findall(r"\b(D\d{3}|FIXTURE\d+)\b", excerpt)):
            if cited_doc in visible_doc_ids:
                edges.append({"kind": "cites", "src": m["id"], "dst": cited_doc})

    return {"nodes": nodes, "edges": edges}
