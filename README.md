# Kema

Answer questions like "What is the current approved release window for Atlas checkout, and why did it change?" from the INNOVEDAM 2026 PS01 dataset — with as-of correctness, RBAC, and citations.

Stack: FastAPI + React (TypeScript) + one Postgres with pgvector. See the PRD / TRD / architecture plan PDFs in this directory.

## Layout

```
backend/    FastAPI app, 11-step query pipeline, eval runner, ingest script
frontend/   React (Vite, TypeScript): Ask, Library, Doc detail, Graph, Eval, Admin screens
```

## Running locally

```bash
# 1. Database
docker compose up -d db

# 2. Backend
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
psql "$DATABASE_URL" -f app/db/schema.sql   # create tables
uvicorn app.main:app --reload               # http://localhost:8000

# 3. Ingest the PS01 xlsx (idempotent)
python scripts/ingest_dataset.py path/to/PS01.xlsx

# 4. Frontend
cd ../frontend
npm install
npm run dev                                 # http://localhost:5173
```

`docker compose up --build` also starts the backend and frontend if you prefer containers.

## Exit test for the scaffold (build order step 1)

After ingest, `GET /api/health` must report row counts 30 people / 20 projects / 100 documents / 500 messages / 50 tasks / 20 meetings / 14 practice queries / 3 access rules.
