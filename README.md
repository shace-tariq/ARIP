# Talent Intelligence Platform

An ML portfolio project: semantic resume search and AI-assisted candidate
matching over an async ingestion pipeline.

> **Status: M4 — AI resume matching.** End to end: upload a resume (PDF/
> DOCX/TXT/image, OCR fallback) → background worker parses it into a
> structured candidate and generates Sentence-Transformer embeddings →
> create a job description (embedded on the spot) → semantic search ranks
> candidates by cosine similarity (pgvector/HNSW) → AI match scoring
> combines semantic similarity, skill overlap, and experience alignment
> into a transparent score, narrated by an LLM (Claude, or the offline Mock
> provider by default). See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Stack

| Layer | Technology |
|---|---|
| Frontend | Next.js (App Router), TypeScript, TailwindCSS, shadcn/ui |
| Backend | FastAPI, Python 3.12 |
| Database | PostgreSQL + pgvector |
| Cache / Queue | Redis (+ arq workers) |
| Object storage | MinIO (S3-compatible) |
| Embeddings | Sentence-Transformers (`all-MiniLM-L6-v2`, 384-dim) |
| Vector search | pgvector (HNSW, cosine) |
| LLM | Anthropic Claude (Mock provider by default, no key required) |

## Repository layout (top level)

```
backend/     FastAPI app, arq workers, ML abstractions, tests
frontend/    Next.js app
docker/      Container init assets (e.g. postgres init.sql)
docs/        Architecture document + ADRs
.github/     CI workflows
docker-compose.yml            base stack
docker-compose.override.yml   local dev (hot reload)
```

## Quick start (Docker — recommended)

Prerequisites: Docker + Docker Compose.

```bash
# 1. Create your local env file from the template
cp .env.example .env

# 2. Build and start the full stack
docker compose up --build
```

Services:

| Service | URL |
|---|---|
| Frontend | http://localhost:3000 |
| Backend API | http://localhost:8000 |
| API docs (Swagger) | http://localhost:8000/docs |
| Health probe | http://localhost:8000/health |
| Metrics | http://localhost:8000/metrics |
| MinIO console | http://localhost:9001 |

The frontend home page renders the backend health payload — if it shows
`status: ok`, the walking skeleton is wired end-to-end.

## Local development without Docker

You still need Postgres, Redis, and MinIO running (the compose file is the
easy way to get those), plus the `tesseract-ocr` binary installed locally
for OCR fallback (§9) — e.g. `apt install tesseract-ocr` / `brew install
tesseract` / the [Windows installer](https://github.com/UB-Mannheim/tesseract/wiki).
Then:

### Backend

```bash
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install ".[dev]"
cp .env.example .env
alembic upgrade head                 # create schema + seed roles/permissions
uvicorn app.main:app --reload        # API on :8000
arq app.workers.main.WorkerSettings  # worker (separate terminal)
```

**Database migrations (Alembic):**

```bash
alembic upgrade head                 # apply all migrations
alembic revision --autogenerate -m "message"   # create a new migration
alembic downgrade -1                 # roll back one migration
```

The initial migration seeds two system roles — `admin` and `recruiter` —
and their permissions. Registering (`POST /api/v1/auth/register`) creates a
new organization and its first (admin) user. See
[docs/adr/0002-authentication-and-csrf-strategy.md](docs/adr/0002-authentication-and-csrf-strategy.md)
for the token/CSRF design.

**Try the ML pipeline** (after registering and grabbing an access token):

```bash
# Upload a resume — parsed + embedded by the worker
curl -X POST localhost:8000/api/v1/resumes -H "Authorization: Bearer $TOKEN" \
  -F "file=@resume.pdf"

# Create a job description — embedded immediately
curl -X POST localhost:8000/api/v1/jobs -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"title":"Backend Engineer","raw_text":"Python, AWS, Docker, 5+ years"}'

# Semantic search: rank resumes against a job by cosine similarity
curl -X POST localhost:8000/api/v1/search -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" -d '{"job_id":"<job_id>","limit":10}'

# AI match: score + skill overlap + LLM explanation for one candidate
curl -X POST localhost:8000/api/v1/match -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"job_id":"<job_id>","candidate_id":"<candidate_id>"}'
```

By default `GENERATION_PROVIDER=mock` (deterministic, offline, no API key).
Set `GENERATION_PROVIDER=claude` and `ANTHROPIC_API_KEY=...` in `.env` for
real LLM-written match explanations.

### Frontend

```bash
cd frontend
npm install
cp .env.example .env.local
npm run dev                          # app on :3000
```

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

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — system design (source of truth)
- [docs/adr/](docs/adr/) — architecture decision records
