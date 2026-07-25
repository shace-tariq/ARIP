# AI Resume Intelligence Platform

FastAPI + Supabase + pgvector backend with a Next.js frontend for resume
ingestion, semantic search, and AI-assisted candidate matching.

## Architecture

The backend is designed for Vercel as a lightweight API function:

- API, auth, storage, search, matching, and LLM narration run in FastAPI.
- Supabase Postgres stores relational data and pgvector embeddings.
- Supabase Storage stores uploaded resume files.
- Production embeddings use a remote provider (`EMBEDDING_PROVIDER=huggingface_api`).
- Local development can still use SentenceTransformers/Torch with
  `pip install ".[dev]"`.
- TXT, DOCX, and text-native PDFs can be parsed in the API without native OCR
  packages. Scanned PDFs/images should use a dedicated parser/OCR service via
  `DOCUMENT_PARSER_PROVIDER=remote_http`.

This keeps Vercel's serverless bundle small while preserving local ML and OCR
workflows.

## Features

- **Resumes** — upload, list, preview, replace, delete. See
  [docs/RESUME_MANAGEMENT_API.md](docs/RESUME_MANAGEMENT_API.md).
- **Jobs** — create, list (with pagination + search), view, edit, delete job
  descriptions. Each create/edit re-embeds the job so semantic search and AI
  matching stay in sync. See
  [docs/JOB_MANAGEMENT_API.md](docs/JOB_MANAGEMENT_API.md). Frontend pages
  live under `/jobs`.
- **Search & matching** — semantic candidate search and AI match scoring
  against a job (`/api/v1/search`, `/api/v1/match`). `/api/v1/match/by-job`
  runs the full ranked workflow (job → pgvector search → top-N candidates →
  score breakdown, strengths/weaknesses, hiring recommendation, confidence,
  LLM explanation) behind the `/matches` frontend page.
- **ML suitability model** — a real trained scikit-learn/XGBoost classifier
  (compared: Logistic Regression, Random Forest, XGBoost; selected by
  ROC-AUC) predicts a candidate-suitability probability that drives the
  final ranking in `/api/v1/match/by-job`, alongside `GET
  /api/v1/match/model-info` (algorithm, metrics, feature importance) shown
  in the `/matches` page's "Model Info" panel. Full methodology, dataset
  generation, and retraining instructions: [docs/ML_PIPELINE.md](docs/ML_PIPELINE.md).

## Backend Setup

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install ".[dev]"
copy .env.example .env
alembic upgrade head
uvicorn app.main:app --reload
```

Install the system `tesseract-ocr` binary locally if you want OCR fallback for
scanned PDFs or image resumes.

## Vercel Backend Environment

Set the Vercel project root to `backend` and configure:

```text
ENVIRONMENT=production
DATABASE_URL=<Supabase transaction-pooler URL>
SUPABASE_URL=<Supabase project URL>
SUPABASE_ANON_KEY=<Supabase anon key>
SUPABASE_SERVICE_ROLE_KEY=<Supabase service role key>
SUPABASE_STORAGE_BUCKET=resumes
JWT_SECRET=<random 32+ byte secret>
CORS_ORIGINS=https://<frontend-project>.vercel.app
COOKIE_SAMESITE=none
COOKIE_SECURE=true
MAX_UPLOAD_SIZE_MB=4
EMBEDDING_PROVIDER=huggingface_api
HUGGINGFACE_API_KEY=<Hugging Face token>
GENERATION_PROVIDER=mock
```

Use `GENERATION_PROVIDER=claude` plus `ANTHROPIC_API_KEY` when you want real
Claude explanations.

For scanned PDFs/images in production, deploy a separate parser/OCR worker and
also set:

```text
DOCUMENT_PARSER_PROVIDER=remote_http
DOCUMENT_PARSER_URL=https://<parser-service>/extract
DOCUMENT_PARSER_API_KEY=<optional shared secret>
```

The remote parser endpoint should accept multipart field `file` and return JSON:

```json
{ "text": "extracted resume text", "used_ocr": true }
```

## Frontend Setup

```bash
cd frontend
npm install
copy .env.example .env.local
npm run dev
```

Set `NEXT_PUBLIC_API_BASE_URL` to the deployed backend URL for production.

## Quality Gates

```bash
cd backend
ruff check .
mypy app
pytest

cd ../frontend
npm run lint
npm run typecheck
npm run build
```
