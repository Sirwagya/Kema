# Deploying Kema (production)

Topology: **Neon Postgres (pgvector)** <- **backend** (FastAPI, `backend/Dockerfile`) <- **frontend** (nginx serving the Vite build and proxying `/api`, `frontend/Dockerfile`).
Railway runs the two containers as two services from this one repo. The Oracle VM + Cloudflare Pages route in the README still works with the same images.

## 1. Neon (database)
1. Create a Neon project and a database named `kema`.
2. Copy the **pooled** connection string (host contains `-pooler`). Keep `sslmode=require`.
   `postgres://`, `postgresql://` and `postgresql+psycopg://` are all accepted.
3. Nothing else: the backend runs `CREATE EXTENSION vector` and creates every table on start.

## 2. Backend service (Railway)
- New service from the GitHub repo, **Root Directory `backend`** (it picks up `backend/railway.json`: Dockerfile build, healthcheck `/api/livez`).
- Variables (names; see the table below): `DATABASE_URL`, `KEMA_DEMO_AUTH=0`, `KEMA_ADMIN_USERNAME`, `KEMA_ADMIN_PASSWORD`, `ALLOWED_ORIGINS`, `GROQ_API_KEY`, plus optional ones.
- Networking: generate a public domain only if the frontend will call it directly (option B). For option A add `HOST=::` so Railway private networking (IPv6) can reach it.

## 3. Frontend service (Railway)
- New service from the same repo, **Root Directory `frontend`** (`frontend/railway.json`).
- Option A (recommended, no CORS needed): set `BACKEND_URL=http://<backend-service>.railway.internal:8000` (no trailing slash; use the port the backend listens on, `PORT` if you set it). The browser only talks to the frontend domain; nginx proxies `/api`.
- Option B: set build variable `VITE_API_BASE_URL=https://<backend-public-domain>` (no trailing slash) and set the backend's `ALLOWED_ORIGINS` to the frontend's public URL.
- Generate a public domain for the frontend.

## 4. First login and data
- With `KEMA_DEMO_AUTH=0` the seeded `manager/staff/external` logins are refused. Sign in as the Manager created from `KEMA_ADMIN_USERNAME` / `KEMA_ADMIN_PASSWORD` (created on first boot, only if missing, password at least 12 characters).
- Admin screen -> Dataset Ingest -> upload the PS01 `.xlsx`. Health must show 30 people / 20 projects / 100 documents (+1 fixture) / 500 messages / 50 tasks / 20 meetings / 14 practice queries / 3 access rules.
- More users: `KEMA_NEW_PASSWORD=... python scripts/create_user.py USERNAME Staff "Display Name"` run from `backend/` with `DATABASE_URL` set (for example `railway run`).

## 5. Check it
- `GET <backend>/api/livez` -> `{"status":"ok"}` (no DB). `GET /api/health` -> row counts and embedding coverage 1.0.
- Browser: sign in, ask the Atlas release-window question, expect D003 + N001 citations.
- Security headers (`X-Content-Type-Options`, `X-Frame-Options`) and `X-Request-ID` on every API response; rate limits 10 logins/min and 30 queries/min.

## Environment variables
| Name | Service | Required | Purpose |
|---|---|---|---|
| `DATABASE_URL` | backend | yes | Neon pooled connection string |
| `KEMA_DEMO_AUTH` | backend | yes, `0` | disables seeded demo accounts |
| `KEMA_ADMIN_USERNAME`, `KEMA_ADMIN_PASSWORD` | backend | yes (first boot) | first Manager account |
| `KEMA_ADMIN_DISPLAY_NAME` | backend | no | name shown in the UI |
| `ALLOWED_ORIGINS` | backend | option B only | comma-separated frontend origins for CORS |
| `GROQ_API_KEY` (plus `LLM_PROVIDER=groq`, `EMBEDDING_PROVIDER=local`) | backend | recommended | generated answers; without it Kema runs in local extractive mode |
| `LLM_MODEL`, `EMBEDDING_PROVIDER`, `EMBEDDING_MODEL`, `EMBEDDING_DIM` | backend | no | model overrides (default embeddings: local, 1536) |
| `KEMA_LOGIN_RATE_PER_MIN`, `KEMA_QUERY_RATE_PER_MIN` | backend | no | rate limits (10 / 30, `0` disables) |
| `PORT`, `HOST` | backend | no | Railway injects `PORT`; set `HOST=::` for private networking |
| `BACKEND_URL` | frontend | option A | upstream for the `/api` proxy |
| `VITE_API_BASE_URL` | frontend (build) | option B | direct API base URL |
| `PORT` | frontend | no | injected by Railway |

## Notes
- Single backend instance on purpose: the answer cache and rate limiter are in-process.
- Neon free tier scales to zero: the first request after idle can take a few seconds. `/api/livez` never touches the DB, so the platform healthcheck does not restart the container during a cold start.
- Rotate any key that was ever pasted into chat or committed; set secrets only as platform variables.

## Render (free tier alternative)

`render.yaml` at the repo root defines both services (Docker, free plan). Database stays on Neon: Render's free Postgres expires after 30 days, is 1 GB, and Kema needs pgvector.

1. Render dashboard -> New -> Blueprint -> pick this repo. Fill the prompted values: `DATABASE_URL` (Neon pooled URL), `KEMA_ADMIN_USERNAME`, `KEMA_ADMIN_PASSWORD`, `GROQ_API_KEY`, `ALLOWED_ORIGINS`, `BACKEND_URL`.
2. Free services cannot use Render's private network, so set `BACKEND_URL` to the backend's public URL (`https://kema-backend.onrender.com`). nginx then proxies `/api` to it, so the browser stays same-origin and `ALLOWED_ORIGINS` can be the frontend URL.
3. Free limits: services sleep after 15 minutes idle (about 1 minute cold start; Neon also cold-starts), 750 instance hours a month, filesystem is ephemeral (Kema keeps state in Postgres, so this is fine), single instance.

LLM note: the Groq key goes in `GROQ_API_KEY` (default model `openai/gpt-oss-120b`, override with `LLM_MODEL`). Groq has no embeddings API, so keep `EMBEDDING_PROVIDER=local`. Without a key Kema runs in local extractive mode.
