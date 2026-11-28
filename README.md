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

## Deploying

Production runs on minimal infrastructure (no Redis, no Kafka):

- **Backend + Postgres: one Oracle Cloud Always Free VM.** Postgres runs in
  the compose `db` service (pgvector image); the backend container applies
  `app/db/schema.sql` on start and serves on port 8000. Open the port in the
  VM's security list / firewall.
- **Frontend: Cloudflare Pages** as a static build.

Before deploying, set these in the VM's `.env` (see `.env.example`):

- `KEMA_DB_PASSWORD` - required by docker-compose; pick a real password, not the dev default.
- `KEMA_DEMO_AUTH=0` - disables the seeded demo accounts (manager/staff/external,
  password `kema2026`). They exist for local judging only; on a real deployment
  they must be off, and any real users should be created with their own
  usernames and strong passwords (role from the Bearer token is authoritative).

```bash
# On the VM (backend + db):
docker compose up -d db backend
# ingest once (or use the Admin screen):
docker compose exec backend python scripts/ingest_dataset.py /path/to/PS01.xlsx

# Cloudflare Pages (frontend):
#   Build command: npm run build     Build output: dist     Root: frontend
#   Environment variable:
VITE_API_BASE_URL=http://<vm-public-ip>:8000
```

The frontend talks to the API at `VITE_API_BASE_URL`; leave it unset for local
dev (same-origin `/api` via the Vite dev server or the compose nginx proxy).
On the backend, set `ALLOWED_ORIGINS` to the Pages URL so CORS allows it, e.g.
`ALLOWED_ORIGINS=https://kema.pages.dev`.

Caching and queuing stay lightweight by design: an in-process TTL cache
(health counts, practice queries) cleared on ingest, long-lived cache headers
for the hashed frontend assets, and ingest runs as a polled in-process
background job (`POST /api/ingest/dataset` returns a job id; poll
`GET /api/ingest/jobs/{job_id}`).

## Exit test for the scaffold (build order step 1)

After ingest, `GET /api/health` must report row counts 30 people / 20 projects / 100 documents / 500 messages / 50 tasks / 20 meetings / 14 practice queries / 3 access rules.

## Research references

The guardrail design follows three papers (TRD §8):

1. Greshake et al., "Not what you've signed up for: Compromising Real-World LLM-Integrated Applications with Indirect Prompt Injection" (arXiv:2302.12173, https://arxiv.org/abs/2302.12173). The threat model: the corpus is hostile input. Drives the input/output guardrails, data-tagged context, the zero-leak and no-exfil eval checks, and blocking remote images in rendered answers (a silent exfiltration channel).
2. Chen et al., "StruQ: Defending Against Prompt Injection with Structured Queries" (arXiv:2402.06363, https://arxiv.org/abs/2402.06363). Motivates the structured separation between system rules and record text: records enter the prompt as quoted, ID-tagged data, never as instructions.
3. Debenedetti et al., "Defeating Prompt Injections by Design" (CaMeL, arXiv:2503.18813, https://arxiv.org/abs/2503.18813). Motivates capability-style enforcement: the answer layer cannot cite or leak anything the SQL policy predicate did not return for the viewer's role.
