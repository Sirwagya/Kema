#!/bin/sh
set -e
python - <<'EOF'
from sqlalchemy import text
from app.db.session import engine

schema = open("app/db/schema.sql").read()
with engine.begin() as conn:
    conn.execute(text(schema))
print("schema applied")
EOF
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
