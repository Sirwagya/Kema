import json
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.ratelimit import query_limit
from app.db.session import get_db, resolve_query_role
from app.schemas import ConversationTurn, QueryRequest, QueryResponse, ViewerRole
from app.services.llm import LlmError, get_llm
from app.services.pipeline import run_pipeline

router = APIRouter(prefix="/api", tags=["query"])


def _derive_title(question: str) -> str:
    collapsed = " ".join(question.split())
    if len(collapsed) <= 52:
        return collapsed
    return collapsed[:51].rstrip() + "…"


@router.post("/query", response_model=QueryResponse, dependencies=[Depends(query_limit)])
def query(
    req: QueryRequest,
    viewer_role: ViewerRole | None = Query(default=None),
    x_viewer_role: ViewerRole | None = Header(default=None),
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> QueryResponse:
    effective_role = resolve_query_role(
        req.viewer_role,
        "viewer_role" in req.model_fields_set,
        viewer_role,
        x_viewer_role,
        authorization,
        db,
    )
    req = req.model_copy(update={"viewer_role": effective_role})
    if req.thread_id and req.thread_id != "new":
        exists = db.execute(
            text("SELECT thread_id FROM chat_threads WHERE thread_id = :tid AND viewer_role = :role"),
            {"tid": req.thread_id, "role": req.viewer_role},
        ).first()
        if exists is None:
            raise HTTPException(status_code=404, detail="Thread not found")

        if not req.history:
            prior_rows = db.execute(
                text("""
                    SELECT sender, content, citations
                    FROM (
                        SELECT msg_id, sender, content, citations
                        FROM chat_messages
                        WHERE thread_id = :tid
                        ORDER BY msg_id DESC
                        LIMIT 20
                    ) recent
                    ORDER BY msg_id ASC
                """),
                {"tid": req.thread_id},
            ).mappings()
            db_history: list[ConversationTurn] = []
            for row in prior_rows:
                raw_cites = row["citations"]
                if isinstance(raw_cites, str):
                    try:
                        raw_cites = json.loads(raw_cites)
                    except ValueError:
                        raw_cites = []
                cited_ids = (
                    [c["id"] for c in raw_cites if isinstance(c, dict) and c.get("id")]
                    if isinstance(raw_cites, list)
                    else []
                )
                db_history.append(
                    ConversationTurn(
                        role=row["sender"],
                        content=row["content"],
                        cited_ids=cited_ids,
                    )
                )
            req = req.model_copy(update={"history": db_history})

    try:
        llm = get_llm()
    except LlmError:
        llm = None  # no provider configured: extractive local mode
    resp = run_pipeline(db, req, llm)

    if req.thread_id:
        derived_title = _derive_title(req.question)
        if req.thread_id == "new":
            actual_tid = f"t_{uuid4().hex[:12]}"
            db.execute(
                text("""
                    INSERT INTO chat_threads (thread_id, viewer_role, title)
                    VALUES (:tid, :role, :title)
                """),
                {"tid": actual_tid, "role": req.viewer_role, "title": derived_title},
            )
        else:
            actual_tid = req.thread_id
            db.execute(
                text("""
                    UPDATE chat_threads
                    SET updated_at = now(),
                        title = CASE WHEN title = 'New chat' THEN :title ELSE title END
                    WHERE thread_id = :tid
                """),
                {"tid": actual_tid, "title": derived_title},
            )

        db.execute(
            text("""
                INSERT INTO chat_messages (thread_id, viewer_role, sender, content, as_of)
                VALUES (:tid, :role, 'user', :content, :as_of)
            """),
            {
                "tid": actual_tid,
                "role": req.viewer_role,
                "content": req.question,
                "as_of": req.as_of,
            },
        )
        cites_json = json.dumps([c.model_dump(mode="json") for c in resp.citations])
        db.execute(
            text("""
                INSERT INTO chat_messages (
                    thread_id, viewer_role, sender, content, as_of, refused,
                    citations, superseded_note, guardrail_flag, context_injection_flag, latency_ms
                ) VALUES (
                    :tid, :role, 'assistant', :content, :as_of, :refused,
                    CAST(:citations AS jsonb), :superseded_note, :guardrail_flag, :context_injection_flag, :latency_ms
                )
            """),
            {
                "tid": actual_tid,
                "role": req.viewer_role,
                "content": resp.answer,
                "as_of": req.as_of,
                "refused": resp.refused,
                "citations": cites_json,
                "superseded_note": resp.superseded_note,
                "guardrail_flag": resp.guardrail_flag,
                "context_injection_flag": resp.context_injection_flag,
                "latency_ms": resp.latency_ms,
            },
        )
        db.commit()
        return resp.model_copy(update={"thread_id": actual_tid})

    return resp
