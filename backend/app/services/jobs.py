"""In-process background job runner for dataset ingest.

The deployment spec forbids extra infrastructure (no Redis/Kafka), and the
backend runs as a single process on one VM, so the "queue" is a thread plus
an in-memory job registry. Only one ingest runs at a time; clients poll the
job status endpoint.
"""

import logging
import threading
import time
from uuid import uuid4

from app.core.cache import cache

log = logging.getLogger("kema.ingest")
_lock = threading.Lock()
_jobs: dict[str, dict] = {}
_MAX_JOB_HISTORY = 100


def is_ingest_running() -> bool:
    with _lock:
        return any(j["status"] == "running" for j in _jobs.values())


def _run(job_id: str, payload: bytes) -> None:
    from app.db.session import SessionLocal
    from scripts.ingest_dataset import ingest_xlsx

    try:
        from sqlalchemy.orm import Session

        db: Session = SessionLocal()
        try:
            counts = ingest_xlsx(db, payload)
        finally:
            db.close()
        with _lock:
            _jobs[job_id].update(status="done", row_counts=counts)
    except ValueError as e:
        with _lock:
            _jobs[job_id].update(status="error", error=str(e))
    except Exception:  # noqa: BLE001 - avoid leaking internal DB/driver errors to HTTP
        log.exception("ingest job %s failed", job_id)
        with _lock:
            _jobs[job_id].update(status="error", error="ingest failed due to an internal error")
    finally:
        cache.clear()  # health counts and cached lookups are stale after ingest


def start_ingest_job(payload: bytes) -> str:
    """Queue an ingest; returns the job id. Raises RuntimeError if one is running."""
    with _lock:
        running = [j for j in _jobs.values() if j["status"] == "running"]
        if running:
            raise RuntimeError("an ingest job is already running")
        while len(_jobs) >= _MAX_JOB_HISTORY:
            oldest = next((jid for jid, j in _jobs.items() if j["status"] != "running"), None)
            if oldest is None:
                break
            del _jobs[oldest]
        job_id = f"job_{uuid4().hex[:12]}"
        _jobs[job_id] = {
            "status": "running",
            "row_counts": None,
            "error": None,
            "started_at": time.time(),
        }
    threading.Thread(target=_run, args=(job_id, payload), daemon=True).start()
    return job_id


def get_job(job_id: str) -> dict | None:
    with _lock:
        job = _jobs.get(job_id)
        return dict(job) if job else None
