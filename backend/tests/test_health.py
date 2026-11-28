"""Health endpoint returns the expected scaffold shape without a live database."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_route_registered():
    # Scaffold-level check: route exists and OpenAPI documents the 12 endpoints.
    paths = client.get("/openapi.json").json()["paths"]
    expected = {
        "/api/health",
        "/api/query",
        "/api/documents",
        "/api/documents/{doc_id}",
        "/api/projects",
        "/api/meetings",
        "/api/people",
        "/api/practice-queries",
        "/api/eval/run",
        "/api/eval/runs",
        "/api/ingest/dataset",
        "/api/graph/{project_id}",
    }
    assert expected <= set(paths), f"missing: {expected - set(paths)}"
