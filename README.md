# Talent Intelligence Platform

AI-powered candidate matching, ranking, and recruiter intelligence.

> **Status: M2 — ingestion & parsing.** Infrastructure (M0), identity &
> authentication (M1), and resume upload/parsing (M2) are in place: upload a
> resume, it's parsed (PDF/DOCX/TXT/image, OCR fallback) into a structured
> candidate with matched skills. Embeddings, ranking, and AI features arrive
> in later milestones. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for
> the full design and milestone plan.

## Stack

| Layer | Technology |
|---|---|
| Frontend | Next.js (App Router), TypeScript, TailwindCSS, shadcn/ui |
| Backend | FastAPI, Python 3.12 |
| Database | PostgreSQL + pgvector |
| Cache / Queue | Redis (+ arq workers) |
| Object storage | MinIO (S3-compatible) |
| ML | Sentence-Transformers / PyTorch (embeddings), Generation Engine (LLM) |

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
