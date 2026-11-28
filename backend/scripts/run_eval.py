"""CLI eval runner (PRD G6): run all 14 practice queries and print a pass/fail report.

Usage:
    python scripts/run_eval.py
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.db.session import SessionLocal
from app.routers.eval import evaluate_practice_queries
from app.services.llm import LlmError, get_llm


def _percentile(values: list[int], pct: float) -> int:
    if not values:
        return 0
    ordered = sorted(values)
    idx = max(0, min(len(ordered) - 1, math.ceil(pct * len(ordered)) - 1))
    return ordered[idx]


def main() -> None:
    try:
        llm = get_llm()
    except LlmError:
        llm = None

    with SessionLocal() as db:
        report = evaluate_practice_queries(db, llm)

    latencies = [r.got.latency_ms for r in report.results]
    print(f"Kema Eval Run #{report.run_id} ({report.ran_at.isoformat()})")
    print("-" * 88)
    for r in report.results:
        status = "PASS" if r.passed else "FAIL"
        cites = ", ".join(c.id for c in r.got.citations) or "-"
        print(f"{r.query_id:<5} | {r.expected:<6} | {status:<4} | {r.got.latency_ms:>4} ms | cites={cites:<12} | {r.notes}")
    print("-" * 88)
    print(
        f"Score: {report.passed_count}/{report.total} passed | "
        f"p50={_percentile(latencies, 0.50)} ms | p95={_percentile(latencies, 0.95)} ms"
    )
    if report.passed_count != report.total:
        sys.exit(1)


if __name__ == "__main__":
    main()
