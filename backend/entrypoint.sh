#!/bin/sh
set -e
python - <<'EOF'
from app.db.session import engine

schema = open("app/db/schema.sql").read()
with engine.begin() as conn:
    # exec_driver_sql: the schema file is multi-statement, which text() rejects.
    conn.exec_driver_sql(schema)
print("schema applied")
EOF
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
