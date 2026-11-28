"""Tiny in-process TTL cache.

Deployment runs a single backend process on one VM, and the spec forbids
extra infrastructure (no Redis), so caching is an in-process dict with a
lock. Entries expire by TTL and the whole cache is cleared on ingest.
"""

import threading
import time
from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")


class TtlCache:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._store: dict[str, tuple[float, object]] = {}

    def get_or_set(self, key: str, ttl_s: float, producer: Callable[[], T]) -> T:
        now = time.monotonic()
        with self._lock:
            hit = self._store.get(key)
            if hit is not None and hit[0] > now:
                return hit[1]  # type: ignore[return-value]
        value = producer()
        with self._lock:
            self._store[key] = (now + ttl_s, value)
        return value

    def clear(self) -> None:
        with self._lock:
            self._store.clear()


cache = TtlCache()
