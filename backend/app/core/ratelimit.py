"""Small in-process sliding-window rate limiter (no new dependency).

Per-process by design: the TRD deploys one backend instance. If this is ever
scaled out, move the counters to Postgres or Redis. Limits come from env so ops
can tune them without a code change; 0 disables a limit.
"""

import os
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request


class SlidingWindowLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, limit: int, window_s: float = 60.0) -> float | None:
        """Record a hit. Returns None if allowed, else seconds until a slot frees."""
        if limit <= 0:
            return None
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] >= window_s:
                q.popleft()
            if len(q) >= limit:
                return max(0.1, window_s - (now - q[0]))
            q.append(now)
            return None

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = SlidingWindowLimiter()


def client_key(request: Request) -> str:
    """Token if signed in, else the caller's address (first X-Forwarded-For hop
    when behind nginx/Cloudflare)."""
    auth = request.headers.get("authorization", "").removeprefix("Bearer ").strip()
    if auth:
        return f"tok:{auth[:16]}"
    fwd = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    return f"ip:{fwd or (request.client.host if request.client else 'unknown')}"


def _limit(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


def enforce(bucket: str, env_name: str, default: int, request: Request) -> None:
    wait = limiter.check(f"{bucket}:{client_key(request)}", _limit(env_name, default))
    if wait is not None:
        raise HTTPException(
            status_code=429,
            detail="Too many requests. Please wait a moment and try again.",
            headers={"Retry-After": str(int(wait) + 1)},
        )


def login_limit(request: Request) -> None:
    enforce("login", "KEMA_LOGIN_RATE_PER_MIN", 10, request)


def query_limit(request: Request) -> None:
    enforce("query", "KEMA_QUERY_RATE_PER_MIN", 30, request)
