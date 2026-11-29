import pytest

from app.core.config import get_settings
from app.core.ratelimit import limiter


@pytest.fixture(autouse=True)
def _enable_demo_auth_for_tests(monkeypatch):
    monkeypatch.setenv("KEMA_DEMO_AUTH", "1")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def _reset_rate_limits():
    limiter.reset()
    yield
    limiter.reset()


# Tests that assert on the PS01 dataset. The xlsx is not stored in the repo, so
# on a database without it (CI) they are skipped instead of failing.
_NEEDS_DATASET_FILES = {"test_pipeline.py", "test_formatting.py", "test_cli.py", "test_gemini_provider.py"}
_NEEDS_DATASET_TESTS = {
    "test_catalog_access_queries_per_role",
    "test_thread_creation_persistence_and_multi_turn_followup",
}


def _dataset_loaded() -> bool:
    try:
        from sqlalchemy import text

        from app.db.session import SessionLocal

        with SessionLocal() as db:
            return (db.execute(text("SELECT count(*) FROM documents")).scalar() or 0) > 0
    except Exception:
        return False


def pytest_collection_modifyitems(config, items):
    if _dataset_loaded():
        return
    skip = pytest.mark.skip(reason="PS01 dataset not ingested in this database")
    for item in items:
        fname = item.nodeid.split("::")[0].rsplit("/", 1)[-1]
        if fname in _NEEDS_DATASET_FILES or item.name in _NEEDS_DATASET_TESTS:
            if fname == "test_gemini_provider.py" and item.name != "test_gemini_provider_wraps_remote_protocol_error_in_llm_error":
                continue
            item.add_marker(skip)
