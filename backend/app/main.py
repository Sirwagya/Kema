from pathlib import Path

from fastapi import FastAPI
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
