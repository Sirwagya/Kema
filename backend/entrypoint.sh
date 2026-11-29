#!/bin/sh
set -e
python - <<'PY'
from app.db.session import engine

schema = open("app/db/schema.sql").read()
with engine.begin() as conn:
    # exec_driver_sql: the schema file is multi-statement, which text() rejects.
    conn.exec_driver_sql(schema)
print("schema applied")
PY
# One worker on purpose: the answer cache and rate limiter are in-process.
# PORT is injected by Railway/Render/Fly; HOST=:: serves Railway private networking (IPv6).
exec uvicorn app.main:app --host "${HOST:-0.0.0.0}" --port "${PORT:-8000}" --proxy-headers --forwarded-allow-ips "${FORWARDED_ALLOW_IPS:-127.0.0.1}"
