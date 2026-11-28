"""Ingest the PS01 xlsx into Postgres. Idempotent: wipe + reload preserves all
dataset IDs, so a full reload yields the same state (PRD NFR).

Usage:
    python scripts/ingest_dataset.py path/to/PS01.xlsx
    # or POST the file to /api/ingest/dataset (same code path)
"""

import io
import sys
from pathlib import Path

import openpyxl
from sqlalchemy import text
from sqlalchemy.orm import Session

# sheet name -> (table, ordered column list). Names mirror the dataset exactly.
SHEETS: dict[str, tuple[str, list[str]]] = {
    "People": ("people", ["person_id", "name", "team", "role"]),
    "Projects": ("projects", ["project_id", "project"]),
    "Documents": (
        "documents",
        ["doc_id", "project_id", "title", "status", "timestamp", "author_id", "visibility", "supersedes_doc", "body"],
    ),
    "Messages": (
        "messages",
        ["message_id", "project_id", "timestamp", "author_id", "channel", "visibility", "body"],
    ),
    "Tasks": (
        "tasks",
        ["task_id", "project_id", "owner_id", "title", "status", "due_date", "source_doc", "visibility"],
    ),
    "Meetings": (
        "meetings",
        ["meeting_id", "project_id", "timestamp", "chair_id", "visibility", "transcript_excerpt"],
    ),
    "Practice_Queries": ("practice_queries", ["query_id", "project_id", "viewer_role", "question", "as_of"]),
    "Access_Rules": ("access_rules", ["viewer_role", "allowed_visibility"]),
}

# Insert parents before children so FKs hold on first load.
INSERT_ORDER = [
    "People",
    "Projects",
    "Documents",
    "Messages",
    "Tasks",
    "Meetings",
    "Practice_Queries",
    "Access_Rules",
]


def ingest_xlsx(db: Session, payload: bytes) -> dict[str, int]:
    wb = openpyxl.load_workbook(io.BytesIO(payload), data_only=True)
    available = set(wb.sheetnames)
    missing = [s for s in INSERT_ORDER if s not in available]
    if missing:
        raise ValueError(f"missing sheets in xlsx: {missing}")

    counts: dict[str, int] = {}
    # Timestamp columns need no casting: psycopg adapts datetimes natively and
    # openpyxl already returns them as datetime/date objects.
    for sheet in INSERT_ORDER:
        table, cols = SHEETS[sheet]
        ws = wb[sheet]
        headers = [str(c.value).strip() if c.value is not None else "" for c in ws[1]]
        col_idx = {c: headers.index(c) for c in cols if c in headers}
        if len(col_idx) != len(cols):
            found = set(headers)
            raise ValueError(f"sheet {sheet}: columns {sorted(set(cols) - found)} not found in {sorted(found)}")

        db.execute(text(f"TRUNCATE {table}"))
        rows = []
        for row in ws.iter_rows(min_row=2, values_only=True):
            if all(v is None for v in row):
                continue
            values = []
            for c in cols:
                v = row[col_idx[c]]
                values.append("" if v is None else v)  # blanks = unknown (README convention)
            rows.append(values)
        if rows:
            placeholders = ", ".join(f":{i}" for i in range(len(cols)))
            col_list = ", ".join(cols)
            db.execute(
                text(f"INSERT INTO {table} ({col_list}) VALUES ({placeholders})"),
                [dict(zip(range(len(cols)), r)) for r in rows],
            )
        counts[table] = len(rows)

    db.commit()
    return counts


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("usage: python scripts/ingest_dataset.py <PS01.xlsx>")
    path = Path(sys.argv[1])
    if not path.exists():
        sys.exit(f"file not found: {path}")

    from app.db.session import SessionLocal

    with SessionLocal() as db:
        counts = ingest_xlsx(db, path.read_bytes())
    for table, n in counts.items():
        print(f"{table}: {n} rows")


if __name__ == "__main__":
    main()
