<<<<<<< HEAD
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
   | `CORS_ORIGINS` | your frontend's exact Vercel URL, e.g. `https://your-app.vercel.app` (no trailing slash) |
   | `COOKIE_SAMESITE` | `none` |
   | `COOKIE_SECURE` | `true` |
   | `GENERATION_PROVIDER` | `mock` (default, no key) or `claude` |
   | `ANTHROPIC_API_KEY` | only if `GENERATION_PROVIDER=claude` |
   | `EMBEDDING_PROVIDER` | `sentence-transformers` |

   > **Why `COOKIE_SAMESITE=none`:** the frontend and backend are two
   > separate Vercel projects on different `*.vercel.app` subdomains, which
   > browsers treat as different *sites* (not just different origins) —
   > the default `COOKIE_SAMESITE=strict` would silently prevent the
   > refresh-token cookie from ever being sent back to the backend, breaking
   > login/session-restore. `SameSite=None` requires `Secure`, hence both
   > must be set together. (If you later put both projects under one custom
   > domain as same-site subdomains, e.g. `app.example.com` /
   > `api.example.com`, `strict` works again and is the stricter default.)

4. Deploy. Your API is live at `https://<backend-project>.vercel.app`.

   > **Function size note:** `sentence-transformers` pulls in `torch`, a
   > large package — `requirements.txt` pins the CPU-only build (via
   > `--extra-index-url https://download.pytorch.org/whl/cpu`) to avoid
   > pulling the much larger CUDA/NVIDIA wheel stack, but the combined
   > bundle (torch + transformers + pymupdf + pillow) may still approach or
   > exceed Vercel's per-function size limit. If the deployment fails or is
   > rejected for size, the practical fixes are (a) use a higher size-limit
   > tier if available on your plan, or (b) swap the embedder for a hosted
   > embeddings API behind the same `Embedder` interface
   > (`app/ml/embedder/`) — the abstraction already exists for this swap.
   > This is a known, documented trade-off, not a bug.
   >
   > **OCR note:** the OCR fallback (`pytesseract`) shells out to the
   > system `tesseract-ocr` binary, which Vercel's Python runtime does not
   > provide and cannot install (no apt/system-package step in the build).
   > OCR-dependent uploads (scanned PDFs, direct images, or any PDF whose
   > text layer is too sparse) will fail parsing in this deployment and the
   > resume will end up with `status=failed` and an error message — this is
   > a known, accepted limitation of hosting the backend on Vercel, not a
   > crash or data-loss risk. Text-native PDFs, DOCX, and TXT resumes are
   > unaffected and parse/embed/search/match normally.

### Frontend

1. *New Project* → import the same repo → **Root Directory: `frontend`**.
2. Vercel auto-detects Next.js — no config needed.
3. Add environment variable: `NEXT_PUBLIC_API_BASE_URL` = your backend's
   Vercel URL from the previous step.
4. Deploy.

That's it — no Docker, no servers to manage, no queue to provision.

## 3. Local development (no Docker)

You need a Supabase project (steps above) — there's no local Postgres/MinIO
stack anymore. Install `tesseract-ocr` locally for OCR fallback: `apt install
tesseract-ocr` / `brew install tesseract` / the
[Windows installer](https://github.com/UB-Mannheim/tesseract/wiki). (Note:
Vercel's Python runtime does *not* provide this binary — see the OCR note in
§2 above; OCR only works in local dev under this deployment setup.)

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
| `COOKIE_SAMESITE` | no (default `strict`) | Set to `none` when frontend/backend are on different Vercel projects (different sites); requires `COOKIE_SECURE=true` |
| `COOKIE_SECURE` | no (default `false`) | Set to `true` in production (required if `COOKIE_SAMESITE=none`) |
| `GENERATION_PROVIDER` | no (default `mock`) | `mock` or `claude` |
| `ANTHROPIC_API_KEY` | only if `claude` | Anthropic API key |
| `ANTHROPIC_MODEL` | no | default `claude-sonnet-4-5` |
| `EMBEDDING_PROVIDER` | no (default `sentence-transformers`) | `sentence-transformers` or `fake` (tests) |
| `EMBEDDING_MODEL` / `EMBEDDING_DIMENSION` | no | default `all-MiniLM-L6-v2` / `384` |
| `MAX_UPLOAD_SIZE_MB` | no (default `10`) | **Set to `4` on Vercel** — Vercel hard-caps request bodies at 4.5MB regardless of this setting; a lower value here makes this app's own clean `413` response fire before Vercel's platform-level rejection would |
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

## Troubleshooting

**Login/session-restore silently fails in production (works locally).**
The frontend and backend are two separate `*.vercel.app` projects, which
browsers treat as different *sites* (not just different origins). Set
`COOKIE_SAMESITE=none` and `COOKIE_SECURE=true` as backend environment
variables (see the table above) — without this, the refresh-token cookie
is never sent back to the backend by the browser at all.

**Resume upload returns a platform error (not this app's own JSON error)
for files just under `MAX_UPLOAD_SIZE_MB`.** Vercel hard-caps serverless
function request bodies at **4.5MB**, independent of this app's own
`MAX_UPLOAD_SIZE_MB` setting. Set `MAX_UPLOAD_SIZE_MB=4` on the backend's
Vercel project so this app's own clean `413` fires first; there is no way
to raise Vercel's 4.5MB ceiling itself for a standard serverless function.

**Scanned/image resumes always end up `status=failed` in production, but
work locally.** OCR (`pytesseract`) shells out to the system `tesseract-ocr`
binary. Vercel's Python runtime has no mechanism to install system/OS
packages, so this binary is not present in the deployed function — OCR
cannot work there. This is a known, accepted limitation of hosting the
backend on Vercel (see "Known limitations" below), not a bug to chase.
Text-native PDFs, DOCX, and TXT resumes are unaffected. If OCR support is a
hard requirement, the backend needs to move to a host that allows a custom
Docker image (e.g. Render, Fly.io) so `tesseract-ocr` can be installed at
build time — this is a hosting-provider change and should not be done
without deciding to make that move deliberately.

**Deploy fails, or the function crashes on cold start with something like
`TypeError: unsupported operand type(s) for |: 'type' and 'NoneType'`.**
This codebase uses `X | None`-style type hints (PEP 604), which require
**Python 3.10 or newer** to evaluate at runtime (Pydantic evaluates these
annotations when building its models, even though `from __future__ import
annotations` makes them lazy at the language level). Check which Python
version Vercel actually built the function with in the deployment's build
logs / Project Settings, and set it to 3.12 (matching
`backend/pyproject.toml`'s `requires-python = ">=3.12"`) if a version
picker is available for your project. This has not been empirically
verified against a real Vercel deployment as of this writing — treat it as
the first thing to check if the backend fails to boot.

**Deploy fails with a function-size error.** `sentence-transformers` pulls
in `torch`. `backend/requirements.txt` pins the CPU-only build (via
`--extra-index-url https://download.pytorch.org/whl/cpu`) specifically to
avoid bundling the much larger CUDA/NVIDIA wheel stack, but the combined
bundle (torch + transformers + pymupdf + pillow) may still be large. If it
doesn't fit: check for a higher size-limit tier on your Vercel plan, or
swap the embedder for a hosted embeddings API behind the existing
`Embedder` interface (`backend/app/ml/embedder/`) — no other code needs to
change for that swap.

**`DuplicatePreparedStatementError` / "prepared statement ... does not
exist"** under real traffic. This means `DATABASE_URL` is pointed at
Supabase's port-6543 transaction pooler but the asyncpg statement-cache
workaround isn't taking effect — confirm you're running the code as
committed (`backend/app/db/session.py` sets `connect_args=
{"statement_cache_size": 0}` and `NullPool` specifically for this).

**CORS errors in the browser console.** `CORS_ORIGINS` must be the
frontend's *exact* deployed URL (scheme + host, no trailing slash), set on
the **backend's** Vercel project. A mismatch (wrong scheme, trailing
slash, or pointing at the wrong deployment) will cause every
cross-origin request to be blocked by the browser before it's even sent.

**Alembic migration fails against Supabase.** Make sure you're running
`alembic upgrade head` from a machine with network access to Supabase,
using the **direct** connection string (port 5432) or the **session**
pooler — not the transaction pooler (port 6543) that the app itself uses
at runtime; DDL statements (`CREATE TABLE`, `CREATE INDEX ... USING hnsw`)
are not reliably compatible with transaction-mode pgbouncer.

## Documentation

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — original design document
  (superseded by this README for deployment/infrastructure; the ML pipeline
  design it describes is still accurate)
- [docs/adr/](docs/adr/) — architecture decision records
=======
# ARIP
AI Resume Intelligence Platform
>>>>>>> 1176e728cb3533cbdf0d39e0929ccc0179005f60
