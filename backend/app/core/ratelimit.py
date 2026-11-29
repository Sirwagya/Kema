"""Small in-process sliding-window rate limiter (no new dependency).

Per-process by design: the TRD deploys one backend instance. If this is ever
scaled out, move the counters to Postgres or Redis. Limits come from env so ops
can tune them without a code change; 0 disables a limit.
"""

import hashlib
import os
import threading
import time
from collections import deque

from fastapi import HTTPException, Request

_MAX_TRACKED_KEYS = 4096
_PRUNE_THRESHOLD = 2048


class SlidingWindowLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def _prune_locked(self, now: float, window_s: float) -> None:
        stale = [k for k, dq in self._hits.items() if not dq or now - dq[-1] >= window_s]
        for k in stale:
            del self._hits[k]
        while len(self._hits) >= _MAX_TRACKED_KEYS:
            oldest = next(iter(self._hits))
            del self._hits[oldest]

    def check(self, key: str, limit: int, window_s: float = 60.0) -> float | None:
        """Record a hit. Returns None if allowed, else seconds until a slot frees."""
        if limit <= 0:
            return None
        now = time.monotonic()
        with self._lock:
            if key not in self._hits and len(self._hits) >= _PRUNE_THRESHOLD:
                self._prune_locked(now, window_s)
            q = self._hits.get(key)
            if q is None:
                q = deque()
                self._hits[key] = q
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


def ip_key(request: Request) -> str:
    """Caller IP from peer socket, or rightmost X-Forwarded-For hop when KEMA_TRUST_PROXY=1."""
    if os.environ.get("KEMA_TRUST_PROXY", "").strip().lower() in ("1", "true", "yes"):
        fwd = request.headers.get("x-forwarded-for", "").strip()
        if fwd:
            last_hop = fwd.split(",")[-1].strip()
            if last_hop:
                return f"ip:{last_hop}"
    return f"ip:{request.client.host if request.client else 'unknown'}"


def _verified_token_key(request: Request) -> str | None:
    """Return a bucket key only for an active server-verified session token."""
    from app.db.session import _extract_bearer, _role_from_bearer

    token = _extract_bearer(request.headers.get("authorization"))
    if not token:
        return None
    try:
        role = _role_from_bearer(f"Bearer {token}")
    except Exception:
        return None
    if role is None:
        return None
    return f"tok:{hashlib.sha256(token.encode()).hexdigest()[:16]}"


def client_key(request: Request) -> str:
    """Verified session token if valid, else caller IP."""
    return _verified_token_key(request) or ip_key(request)


def _limit(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


def enforce(bucket: str, env_name: str, default: int, request: Request, *, key: str | None = None) -> None:
    wait = limiter.check(f"{bucket}:{key or client_key(request)}", _limit(env_name, default))
    if wait is not None:
        raise HTTPException(
            status_code=429,
            detail="Too many requests. Please wait a moment and try again.",
            headers={"Retry-After": str(int(wait) + 1)},
        )


def login_limit(request: Request) -> None:
    # Login throttling must never key on caller-supplied Authorization headers.
    enforce("login", "KEMA_LOGIN_RATE_PER_MIN", 10, request, key=ip_key(request))


def query_limit(request: Request) -> None:
    enforce("query", "KEMA_QUERY_RATE_PER_MIN", 30, request)
