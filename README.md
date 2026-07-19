# Talent Intelligence Platform

An ML portfolio project: semantic resume search and AI-assisted candidate
matching, built to be deployed and demoed with **zero infrastructure** —
just Vercel + Supabase.

> **What it demonstrates:** NLP resume parsing (PDF/DOCX/image, OCR
> fallback), Sentence-Transformer embeddings, pgvector similarity search,
> hybrid AI resume/job matching (semantic + skill overlap + experience),
> and LLM-grounded match explanations (Claude, or an offline Mock provider
> by default).

## Architecture

```
                    ┌─────────────────────┐
   Browser  ──────▶ │   Frontend (Vercel)   │
                    │   Next.js App Router  │
                    └──────────┬───────────┘
                               │ HTTPS / JSON
                               ▼
                    ┌─────────────────────┐
                    │   Backend (Vercel)    │
                    │  FastAPI, Python      │
                    │  runtime — one ASGI   │
                    │  serverless function  │
                    └─────┬───────────┬─────┘
                           │           │
              ┌────────────┘           └────────────┐
              ▼                                      ▼
   ┌─────────────────────┐              ┌─────────────────────┐
   │   Supabase Postgres   │              │  Supabase Storage    │
   │   + pgvector (HNSW)   │              │  (resume files)      │
   │   candidates, skills, │              └─────────────────────┘
   │   embeddings, matches │
   └─────────────────────┘
```

Everything the API needs to run lives in **one FastAPI app** and **two
managed services** (Supabase Postgres + Supabase Storage). There is no
queue, cache, or background worker: a resume upload is parsed, OCR'd if
needed, embedded, and matched against jobs **synchronously in the same
request** — the right trade for a project whose purpose is to demonstrate
the ML pipeline, not to be a horizontally-scaled SaaS.

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the original,
more elaborate enterprise-SaaS design this project evolved from (kept
for the record of that design work — superseded by this README).

## Stack

| Layer | Technology |
|---|---|
| Frontend | Next.js (App Router), TypeScript, TailwindCSS, shadcn/ui — **Vercel** |
| Backend | FastAPI, Python 3.12 — **Vercel Python Runtime** (one serverless function) |
| Database | **Supabase Postgres** + pgvector |
| File storage | **Supabase Storage** |
| Embeddings | Sentence-Transformers (`all-MiniLM-L6-v2`, 384-dim) |
| Vector search | pgvector (HNSW, cosine) |
| LLM | Anthropic Claude (Mock provider by default — no key required) |
| Parsing | PyMuPDF (PDF), python-docx (DOCX), pytesseract (OCR fallback) |

## Repository layout (top level)

```
backend/
  app/            FastAPI app, ML abstractions (parser, embedder, generation), services, repositories
  api/index.py    Vercel entrypoint (re-exports the FastAPI ASGI app)
  alembic/        Database migrations (source of truth for schema)
  vercel.json     Vercel Python Runtime config
  requirements.txt
frontend/         Next.js app (zero-config Vercel deploy)
docs/             Original architecture document + ADRs
.github/          CI workflows (lint, type-check, test)
```

## 1. Supabase setup

1. Create a project at [supabase.com](https://supabase.com) (free tier is enough for a demo).
2. **Enable pgvector.** Either:
   - Dashboard: *Database → Extensions → search "vector" → Enable*, or
   - SQL Editor: run
     ```sql
     create extension if not exists vector;
     ```
     (Alembic also runs this defensively on `upgrade head`, so you can skip
     this step and let migrations handle it — see step 4.)
3. **Create the storage bucket** for resumes:
   - Dashboard: *Storage → New bucket* → name it `resumes` (or whatever you
     set `SUPABASE_STORAGE_BUCKET` to) → **Private** (not public) → Create.
   - Or via SQL Editor:
     ```sql
     insert into storage.buckets (id, name, public)
     values ('resumes', 'resumes', false)
     on conflict (id) do nothing;
     ```
4. **Get your connection details** — *Project Settings*:
   - *API*: `Project URL` → `SUPABASE_URL`; `anon public` key → `SUPABASE_ANON_KEY`;
     `service_role` key → `SUPABASE_SERVICE_ROLE_KEY` (server-side only, never expose to the browser).
   - *Database → Connection string*: use the **Transaction pooler** (port
     `6543`) for `DATABASE_URL` — required for serverless (Vercel); the
     direct connection (port `5432`) also works for local development.
5. **Apply the schema** (creates all tables, pgvector columns, HNSW
   indexes, and seeds RBAC roles + the skills dictionary):
   ```bash
   cd backend
   pip install ".[dev]"
   DATABASE_URL="<your Supabase DATABASE_URL>" alembic upgrade head
   ```
   The schema is managed entirely through Alembic migrations (no hand-written
   SQL files to keep in sync) — this is the only step needed to provision
   the database, including the `vector` extension and HNSW indexes.

## 2. Deploy to Vercel

Two Vercel projects from the same GitHub repo (set each project's **Root
Directory** in its Vercel settings):

### Backend

1. *New Project* → import the repo → **Root Directory: `backend`**.
2. Vercel detects `vercel.json` and `requirements.txt` and uses the Python
   runtime automatically.
3. Add the environment variables (Project Settings → Environment Variables):

   | Variable | Value |
   |---|---|
   | `DATABASE_URL` | Supabase transaction-pooler connection string |
   | `SUPABASE_URL` | from Supabase Settings → API |
   | `SUPABASE_ANON_KEY` | from Supabase Settings → API |
   | `SUPABASE_SERVICE_ROLE_KEY` | from Supabase Settings → API |
   | `SUPABASE_STORAGE_BUCKET` | `resumes` |
   | `JWT_SECRET` | a random 32+ byte string |
   | `CORS_ORIGINS` | your frontend's Vercel URL, e.g. `https://your-app.vercel.app` |
   | `GENERATION_PROVIDER` | `mock` (default, no key) or `claude` |
   | `ANTHROPIC_API_KEY` | only if `GENERATION_PROVIDER=claude` |
   | `EMBEDDING_PROVIDER` | `sentence-transformers` |

4. Deploy. Your API is live at `https://<backend-project>.vercel.app`.

   > **Function size note:** `sentence-transformers` (with its `torch`
   > dependency) is a large package. Vercel's Python runtime has a
   > per-function size limit; if the deployment exceeds it, the practical
   > fixes are (a) use Vercel's higher size-limit tier if available on your
   > plan, or (b) swap the embedder for a hosted embeddings API behind the
   > same `Embedder` interface (`app/ml/embedder/`) — the abstraction is
   > already there for exactly this kind of swap. This is a known,
   > documented trade-off of running a real transformer model inside a
   > serverless function, not a bug.

### Frontend

1. *New Project* → import the same repo → **Root Directory: `frontend`**.
2. Vercel auto-detects Next.js — no config needed.
3. Add environment variable: `NEXT_PUBLIC_API_BASE_URL` = your backend's
   Vercel URL from the previous step.
4. Deploy.

That's it — no Docker, no servers to manage, no queue to provision.

## 3. Local development (no Docker)

You need a Supabase project (steps above) — there's no local Postgres/MinIO
stack anymore. Optionally install `tesseract-ocr` locally for OCR fallback
(the Vercel Python runtime environment already has system packages needed
by `pytesseract`'s pure-Python dependencies; for local dev: `apt install
tesseract-ocr` / `brew install tesseract` / the
[Windows installer](https://github.com/UB-Mannheim/tesseract/wiki)).

### Backend

```bash
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install ".[dev]"
cp .env.example .env      # fill in your Supabase values
alembic upgrade head      # create schema + seed roles/permissions/skills
uvicorn app.main:app --reload   # API on :8000
```

Upload → parse → embed all happen inline in the request — there is no
separate worker process to run.

### Frontend

```bash
cd frontend
npm install
cp .env.example .env.local
npm run dev                # app on :3000
```

## 4. Try the ML pipeline

After registering (`POST /api/v1/auth/register`) and grabbing an access token:

```bash
# Upload a resume — parsed, OCR'd if needed, and embedded synchronously
curl -X POST localhost:8000/api/v1/resumes -H "Authorization: Bearer $TOKEN" \
  -F "file=@resume.pdf"

# Create a job description — embedded immediately
curl -X POST localhost:8000/api/v1/jobs -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"title":"Backend Engineer","raw_text":"Python, AWS, Docker, 5+ years"}'

# Semantic search: rank resumes against a job by cosine similarity (pgvector)
curl -X POST localhost:8000/api/v1/search -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" -d '{"job_id":"<job_id>","limit":10}'

# AI match: score + skill overlap + LLM explanation for one candidate
curl -X POST localhost:8000/api/v1/match -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"job_id":"<job_id>","candidate_id":"<candidate_id>"}'
```

By default `GENERATION_PROVIDER=mock` (deterministic, offline, no API key).
Set `GENERATION_PROVIDER=claude` and `ANTHROPIC_API_KEY=...` for real
LLM-written match explanations.

## Environment variables

| Variable | Required | Description |
|---|---|---|
| `DATABASE_URL` | yes | Supabase Postgres connection string (asyncpg driver, use the transaction pooler in production) |
| `SUPABASE_URL` | yes | Supabase project URL |
| `SUPABASE_ANON_KEY` | yes | Supabase anon/public key |
| `SUPABASE_SERVICE_ROLE_KEY` | yes | Supabase service role key (server-side; bypasses RLS) |
| `SUPABASE_STORAGE_BUCKET` | no (default `resumes`) | Storage bucket for uploaded resumes |
| `JWT_SECRET` | yes | Secret for signing access tokens |
| `CORS_ORIGINS` | yes | Comma-separated allowed browser origins |
| `GENERATION_PROVIDER` | no (default `mock`) | `mock` or `claude` |
| `ANTHROPIC_API_KEY` | only if `claude` | Anthropic API key |
| `ANTHROPIC_MODEL` | no | default `claude-sonnet-4-5` |
| `EMBEDDING_PROVIDER` | no (default `sentence-transformers`) | `sentence-transformers` or `fake` (tests) |
| `EMBEDDING_MODEL` / `EMBEDDING_DIMENSION` | no | default `all-MiniLM-L6-v2` / `384` |
| `NEXT_PUBLIC_API_BASE_URL` | yes (frontend) | Backend API base URL |

Full templates: [.env.example](.env.example), [backend/.env.example](backend/.env.example).

## Quality gates

```bash
# Backend
cd backend
ruff check . && ruff format --check .
mypy app
pytest

# Frontend
cd frontend
npm run lint
npm run typecheck
npm run build
```

CI runs the same checks on every push/PR (`.github/workflows/`).

## Documentation

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — original design document
  (superseded by this README for deployment/infrastructure; the ML pipeline
  design it describes is still accurate)
- [docs/adr/](docs/adr/) — architecture decision records
