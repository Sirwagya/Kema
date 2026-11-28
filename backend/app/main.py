from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.routers import (
    access_requests,
    admin,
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

for router in (
    health.router,
    query.router,
    threads.router,
    access_requests.router,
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
