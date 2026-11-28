"""Unit tests for the in-process TTL cache and the ingest job registry."""

import time

from app.core.cache import TtlCache
from app.services.jobs import get_job


def test_ttl_cache_returns_cached_value_until_expiry():
    cache = TtlCache()
    calls = {"n": 0}

    def producer():
        calls["n"] += 1
        return calls["n"]

    assert cache.get_or_set("k", 60.0, producer) == 1
    assert cache.get_or_set("k", 60.0, producer) == 1
    assert calls["n"] == 1


def test_ttl_cache_expires_and_clears():
    cache = TtlCache()
    assert cache.get_or_set("k", 0.05, lambda: "v1") == "v1"
    time.sleep(0.06)
    assert cache.get_or_set("k", 60.0, lambda: "v2") == "v2"

    cache.clear()
    assert cache.get_or_set("k", 60.0, lambda: "v3") == "v3"


def test_unknown_job_returns_none():
    assert get_job("job_does_not_exist") is None
