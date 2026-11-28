import logging
import time
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.db.session import engine
from app.routers import (
    admin,
    auth,
    documents,
    eval,
    graph,
    health,
    ingest,
    meetings,
    people,
    practice_queries,
    projects,
    query,
    threads,
)

app = FastAPI(title="Kema", description="Cited, as-of, RBAC-aware answers over the PS01 corpus")

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("kema.request")


@app.middleware("http")
async def request_context(request: Request, call_next):
    """Request id + one structured log line per request + baseline security headers."""
    rid = request.headers.get("x-request-id", "")[:64] or uuid4().hex[:16]
    start = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        log.exception("rid=%s %s %s unhandled", rid, request.method, request.url.path)
        raise
    ms = (time.perf_counter() - start) * 1000
    response.headers["X-Request-ID"] = rid
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = response.headers.get("Cache-Control", "no-store")
    log.info("rid=%s %s %s -> %s %.0fms", rid, request.method, request.url.path, response.status_code, ms)
    return response


@app.on_event("startup")
def apply_schema() -> None:
    # Idempotent (CREATE IF NOT EXISTS / ON CONFLICT DO NOTHING), same file the
    # docker entrypoint applies - keeps a plain `uvicorn` run self-sufficient.
    schema = (Path(__file__).resolve().parent / "db" / "schema.sql").read_text()
    with engine.begin() as conn:
        conn.exec_driver_sql(schema)


for router in (
    health.router,
    auth.router,
    query.router,
    threads.router,
    documents.router,
    projects.router,
    meetings.router,
    people.router,
    practice_queries.router,
    eval.router,
    ingest.router,
    graph.router,
    admin.router,
):
    app.include_router(router)
