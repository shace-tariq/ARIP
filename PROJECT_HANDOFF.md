# Talent Intelligence Platform — Project Handoff Document

**Generated:** end of a long implementation session, at context-window limit.
**Purpose:** allow a brand-new Claude conversation to continue this project
with zero loss of context. Read this document fully before taking any action.

**⚠️ MOST IMPORTANT FACT: a large amount of work in this document (the
entire "infrastructure simplification pivot" — removing Docker/Redis/ARQ/
MinIO, adding Supabase, synchronous upload flow, Vercel config, README
rewrite) is UNCOMMITTED in the git working tree.** The last git commit
(`06d61ae`) only contains M3/M4 (semantic search + AI matching) on the old
Docker/Redis/ARQ/MinIO architecture. Everything described in this document
as "the pivot" exists as uncommitted file changes. **Commit this work first**
before doing anything else (see §16 Pending Tasks).

---

## 1. Project Overview

**Talent Intelligence Platform** is an ML/NLP portfolio project (originally
scoped as a production SaaS, later explicitly repositioned by the user as a
**GitHub portfolio piece** demonstrating machine learning engineering skills
— NOT a production system). Its purpose is to showcase:

- Resume parsing (PDF/DOCX/TXT/image) with OCR fallback
- NLP structured/skill extraction
- Sentence-Transformer embeddings
- pgvector semantic search (HNSW, cosine similarity)
- Hybrid AI resume/job matching (semantic + skill overlap + experience alignment)
- LLM-grounded match explanations (real Claude integration, or offline Mock)

The project went through two major phases:

1. **Phases M0–M4**: built as a fairly complete modular-monolith SaaS with
   JWT auth, RBAC, Docker Compose, Redis, ARQ background workers, MinIO
   object storage, semantic search, and AI matching.
2. **The "pivot"** (most recent work, uncommitted): the user redefined the
   goal as "ML portfolio project, must be trivially deployable." This
   triggered ripping out ALL infrastructure that existed only to support
   asynchronous processing (Docker Compose, Redis, ARQ, MinIO) and replacing
   it with **Supabase** (Postgres + pgvector + Storage) and a **fully
   synchronous** request flow, targeting **Vercel** (frontend + backend
   Python runtime) as the deployment platform. All ML functionality was
   preserved — only the transport/infrastructure layer was simplified.

**Major technologies (current, post-pivot):**
- Backend: FastAPI (Python 3.12), SQLAlchemy 2.0 (async), Alembic, Pydantic v2
- Database: Supabase Postgres + pgvector extension (HNSW indexes)
- Storage: Supabase Storage (via official `supabase-py` async client)
- Embeddings: `sentence-transformers` (`all-MiniLM-L6-v2`, 384-dim), with a
  deterministic `FakeEmbedder` for tests
- LLM: Anthropic Claude (via `anthropic` SDK) behind a provider-agnostic
  "Generation Engine" abstraction; a `Mock` provider is the zero-config default
- Parsing: PyMuPDF (PDF), python-docx (DOCX), pytesseract (OCR), Pillow
- Auth: JWT access tokens + rotating refresh tokens (httpOnly cookie), Argon2id
- Frontend: Next.js (App Router), TypeScript, TailwindCSS, shadcn/ui conventions
- Deployment target: Vercel (two projects: frontend + backend), Supabase (DB + Storage)
- No Docker, no Redis, no message queue, no background workers (post-pivot)

---

## 2. Current Architecture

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
                    │  runtime — ONE ASGI   │
                    │  serverless function  │
                    └─────┬───────────┬─────┘
                           │           │
              ┌────────────┘           └────────────┐
              ▼                                      ▼
   ┌─────────────────────┐              ┌─────────────────────┐
   │   Supabase Postgres   │              │  Supabase Storage    │
   │   + pgvector (HNSW)   │              │  (resume files)      │
   └─────────────────────┘              └─────────────────────┘
```

### Frontend
- Next.js 15.1.6 (App Router), React 19, TypeScript, TailwindCSS 3.4.
- Only M1-era pages exist: `/` (landing, shows backend health), `/login`
  (auth form), `/dashboard` (protected shell showing user roles/permissions).
- **No UI exists yet for resumes, jobs, search, or match** (M2–M4 features
  are backend/API-only; nothing in the frontend calls those endpoints).
- Client auth context (`src/lib/auth/context.tsx`) does silent session
  restore via the refresh cookie on mount.
- API client (`src/lib/api/client.ts`) is a thin typed fetch wrapper
  (register/login/logout/restoreSession/getCurrentUser/getHealth only —
  no resume/job/search/match calls implemented client-side).

### Backend
- FastAPI app factory in `backend/app/main.py` (`create_app()`), module-level
  `app = create_app()` for ASGI servers / Vercel to import.
- Modular-monolith layout: `api/` (routers, deps, schemas) → `services/`
  (use-case orchestration) → `repositories/` (data access) → `models/` (ORM).
- `ml/` package holds swappable ML abstractions: `parser/`, `embedder/`,
  `generation/` (LLM). `registry/`, `rag/`, `eval/`, `features/`, `explain/`
  exist as empty placeholder packages (deliberately never implemented — see
  §13 design decisions, item on "deliberately skipped infra").
- **No background workers.** The `app/workers/` directory and
  `app/core/queue.py` (arq-based) were deleted in the pivot. Resume
  upload→parse→embed now happens entirely inside the HTTP request handler.

### Database
- Supabase-hosted PostgreSQL with the `pgvector` extension.
- Schema is managed **entirely through Alembic migrations** (4 migrations,
  see §5). No hand-written SQL files are kept as the source of truth.
- Connection via `DATABASE_URL` (asyncpg driver), lazily-created async
  engine/sessionmaker (`app/db/session.py`). Docstring recommends Supabase's
  **Transaction pooler** (port 6543) for serverless deployment.

### Storage
- Supabase Storage, bucket name configurable via `SUPABASE_STORAGE_BUCKET`
  (default `resumes`), private (not public).
- `backend/app/core/storage.py` wraps the official async `supabase-py`
  client (`AsyncClient` via `acreate_client`). Uses the **service role key**
  (bypasses RLS — trusted server-side code, never exposed to the browser).
- Interface: `put_bytes(key, data, content_type)`, `get_bytes(key) -> bytes`
  (raises `StorageObjectNotFoundError` if missing), `ensure_bucket()` (dev
  convenience, creates the bucket if absent), `get_client()` (lazy singleton).
- **This replaced MinIO entirely** — the interface signature was preserved
  so callers (`ResumeService`) didn't need to change.

### Embedding model
- `sentence-transformers`, default model `all-MiniLM-L6-v2` (384 dimensions,
  L2-normalized, no query/passage prompt prefix needed).
- `app/ml/embedder/sentence_transformer.py`: lazy model loading + caching
  (`_model_cache` dict keyed by model name), `sentence-transformers` import
  itself deferred into the loader function (so importing the module never
  forces the heavy torch dependency onto a process that only uses the Fake
  embedder). Encoding offloaded via `asyncio.to_thread`.
- `app/ml/embedder/fake.py`: `FakeEmbedder` — deterministic, offline, uses
  the classic **hashing-trick bag-of-words** technique (not pure per-string
  hashing) so that cosine similarity actually tracks vocabulary overlap —
  used by all tests, never downloads a real model.
- `app/ml/embedder/__init__.py`: `get_embedder()` lazy singleton, selects
  implementation via `EMBEDDING_PROVIDER` setting (`sentence-transformers`
  default, or `fake`). `reset_embedder()` for test isolation.
- Dimension is a **fixed config value** (`EMBEDDING_DIMENSION=384`), not
  auto-detected from the model — must be kept in sync if the model changes.

### LLM provider
- Provider-agnostic **Generation Engine** abstraction
  (`app/ml/generation/`): `GenerationProvider` Protocol, `GenerationRequest`/
  `GenerationResult`/`Message` dataclasses, `GenerationEngine` facade,
  `build_engine()` / `get_generation_engine()` (lazy singleton).
- Two providers registered: `mock` (default, zero-config, deterministic
  echo — `app/ml/generation/providers/mock.py`) and `claude` (real LLM via
  `anthropic` SDK's `AsyncAnthropic` — `app/ml/generation/providers/claude.py`,
  requires `ANTHROPIC_API_KEY`).
- Claude provider extracts system messages into Anthropic's top-level
  `system` param; includes a rough per-model $/token cost estimator for
  observability (best-effort, not billing-grade).
- Selected via `GENERATION_PROVIDER` setting.

### Vector database
- pgvector, used **natively** on Postgres (not a Python-side approximation).
- `app/db/types.py`: `EmbeddingVector` — a `TypeDecorator` that resolves to
  `pgvector.sqlalchemy.Vector(dim)` on the `postgresql` dialect, and plain
  `JSON` (list[float]) on any other dialect (SQLite, used only by
  `Base.metadata.create_all` in hermetic tests). **Alembic migrations only
  ever target real Postgres** — they use `pgvector.sqlalchemy.Vector`
  directly with no dialect branching.
- HNSW indexes created via `postgresql_using="hnsw"`,
  `postgresql_ops={"embedding": "vector_cosine_ops"}` in the migration.
- Similarity search (`app/repositories/resume_embedding.py`,
  `search_similar()`) is **dialect-aware**: on Postgres it issues a native
  `ORDER BY embedding <=> :query LIMIT k` query via
  `Column.op("<=>", return_type=Float)(query_vector)` (the explicit
  `return_type=Float` is REQUIRED — see §14 known issues / bugs fixed); on
  any other dialect it falls back to a Python brute-force cosine ranking
  (`app/ml/embedder/base.py::cosine_similarity`).

### OCR
- `pytesseract` wraps the system `tesseract-ocr` binary (must be installed
  separately on the host / build environment — this is a real external
  dependency, not pure-Python).
- `app/ml/parser/extract.py`: PDF extraction via PyMuPDF (`fitz`); per-page,
  if the text layer is sparse (< `OCR_MIN_CHARS_PER_PAGE`, default 20 chars),
  the page is rendered to an image (`page.get_pixmap(dpi=200)`) and OCR'd.
  Standalone images (`.png`/`.jpg`/`.jpeg`) are OCR'd directly. DOCX via
  `python-docx`. TXT via UTF-8 decode.

### Authentication
- JWT access tokens (short-lived, `ACCESS_TOKEN_TTL_MINUTES=15` default),
  held in-memory client-side (never localStorage).
- Rotating refresh tokens: opaque random value, only a SHA-256 hash
  persisted server-side, delivered via `httpOnly`, `SameSite=strict`
  cookie scoped to `/api/v1/auth`. Rotation + **reuse detection**: replaying
  an already-revoked refresh token revokes the entire token "family"
  (forces re-login) — implemented in `app/services/auth_service.py`.
- Argon2id password hashing (`argon2-cffi`).
- RBAC: `roles` ↔ `permissions` many-to-many, users ↔ roles many-to-many.
  10 permission codes, 2 seeded system roles (`admin` = all permissions,
  `recruiter` = subset). See §5 for exact list.
- `require_permissions(*codes)` dependency factory in `app/api/deps.py`
  guards endpoints; `get_current_user` decodes the JWT and loads the user
  (with eager-loaded roles→permissions to avoid async lazy-load issues).
- CSRF posture documented in `docs/adr/0002-authentication-and-csrf-strategy.md`
  (SameSite=strict cookie + access token never ambient = CSRF-resistant by
  construction; double-submit token deferred as unnecessary under current design).

### Background jobs
- **None.** Deliberately removed in the pivot. Resume upload, text
  extraction, OCR, structured extraction, embedding generation, and
  candidate/skill persistence all happen **synchronously in the single
  `POST /api/v1/resumes` request** (`ResumeService.upload_and_process()`).
  Job description embedding likewise happens synchronously and inline in
  `POST /api/v1/jobs` (`JobService.create()`).

### Deployment architecture
- **Two separate Vercel projects** from the same GitHub repo:
  - Backend: Root Directory = `backend/`. Vercel's Python runtime, detected
    via `backend/vercel.json` (routes all paths to `backend/api/index.py`,
    which does `from app.main import app`) + `backend/requirements.txt`
    (mirrors `pyproject.toml` dependencies, must be kept in sync manually).
  - Frontend: Root Directory = `frontend/`. Zero-config Next.js detection.
- Database + Storage: Supabase project (external managed service, not
  deployed by Vercel).
- **No live deployment has been performed or tested** in this session — no
  real Supabase project or Vercel project was available in this environment.
  All verification was done against a local Docker Postgres container
  standing in for Supabase's Postgres (same wire protocol, pgvector
  available identically) — see §12 Tests and §14 Known Issues.
- **Known deployability risk (documented in README, not resolved):**
  `sentence-transformers` + `torch` is a large dependency that may exceed
  Vercel's per-function size limit. Documented mitigation: swap the
  `Embedder` implementation (interface already supports this) for a hosted
  embeddings API if this becomes a blocker.

---

## 3. Completed Milestones

### M0 — Foundations (walking skeleton)
**Implemented:** Repo scaffolding, Docker Compose (Postgres+pgvector, Redis,
MinIO — later all removed in the pivot), FastAPI app factory, Next.js shell,
CI (ruff/mypy/pytest for backend, lint/typecheck/build for frontend),
structured logging (`structlog`), Trace-ID middleware, Generation Engine
abstraction with only the Mock provider, `/health` endpoint, developer docs.

**Design decisions:** Modular monolith (not microservices) — module
boundaries enforced by folder structure so services could theoretically be
extracted later without a rewrite. Response envelope pattern established
later in M1. Provider-agnostic Generation Engine built from the start (not
retrofitted) so LLM vendor swaps are config-only.

**Files:** `backend/app/main.py`, `backend/app/core/{config,logging}.py`,
`backend/app/observability/trace.py`, `backend/app/ml/generation/`
(base.py, engine.py, providers/mock.py), `backend/app/api/health.py`,
`frontend/src/app/{layout,page}.tsx`, `.github/workflows/*.yml`.

**Commit:** `98bc212` (bootstrap), `708f985` (production-readiness hardening
review: multi-stage non-root Dockerfiles, CI least-privilege permissions +
concurrency, `.gitattributes` for line-ending normalization — this Docker
hardening work is now moot since Docker was removed in the pivot, but the
CI hardening (permissions/concurrency) remains valid and unaffected).

### M1 — Identity & Authentication
**Implemented:** Full identity domain — `organizations`, `users`,
`profiles`, `preferences`, `roles`, `permissions`, `refresh_tokens`,
`audit_logs`. Register/login/refresh/logout flows. Argon2id hashing, JWT
access + rotating refresh cookie with reuse detection, RBAC seeded via
migration, rate limiting (slowapi, in-process memory storage), CORS,
security-headers middleware, deep readiness check (DB + — at the time —
Redis; Redis check later removed in the pivot), API response envelope
(`{data, meta: {trace_id}}`), protected Next.js dashboard shell, client
auth context with silent session restore, `current_user`/
`require_permissions` dependencies, organization-scoped repository base
class (`OrgScopedRepository`).

**Design decisions:** Access token in-memory (XSS-resistant) + refresh in
httpOnly SameSite=strict cookie scoped to `/api/v1/auth` (CSRF-resistant by
construction — ADR 0002). Refresh token rotation with family-based reuse
detection (theft response: revoke entire family, force re-login). Response
envelope for all success payloads; errors stay RFC 9457 `problem+json`.
Every new org's first user is auto-assigned the `admin` role (registration
always creates a new org — no "join existing org" flow exists).

**Files:** `backend/app/models/{organization,user,profile,rbac,refresh_token,audit_log}.py`,
`backend/app/core/security.py`, `backend/app/services/auth_service.py`,
`backend/app/repositories/{user,role,refresh_token,audit_log,organization}.py`,
`backend/app/api/v1/routers/auth.py`, `backend/app/api/v1/schemas/{auth,envelope}.py`,
`backend/app/api/deps.py`, `backend/alembic/versions/304ea7613462_identity_and_auth.py`,
`frontend/src/lib/auth/context.tsx`, `frontend/src/app/(auth)/login/page.tsx`,
`frontend/src/app/(dashboard)/{layout,dashboard/page}.tsx`,
`docs/adr/0002-authentication-and-csrf-strategy.md`.

**Commit:** `021eee4`.

### M2 — Resume Ingestion & Parsing
**Implemented (originally async, later made synchronous in the pivot):**
`Resume`, `Candidate`, `Skill`, `CandidateSkill` models. Object storage
abstraction (originally MinIO, replaced by Supabase Storage in the pivot —
interface unchanged). PDF/DOCX/TXT/image text extraction with OCR fallback.
Heuristic structured extraction (regex for email/phone/years-of-experience,
first-non-empty-line name guess) + dictionary-based skill matching
(`SkillDictionary` — longest-match-first, word-boundary regex, evidence
snippets). 48-entry skills dictionary seeded via migration. Upload/status
API. File-hash-based upload deduplication (idempotency).

**Design decisions:** LLM-based extraction (architecture's "primary"
strategy) was **deliberately deferred** — using the Mock provider for real
candidate data would write placeholder text into records, so only the
"secondary" rule/dictionary strategy was implemented. This decision stands
unchanged through M3/M4/pivot. `SkillDictionary.match()` is reused verbatim
for job descriptions in M4 (no separate JD parsing pipeline).

**Files:** `backend/app/models/{resume,candidate,candidate_skill,skill}.py`,
`backend/app/core/storage.py` (originally MinIO, rewritten in pivot),
`backend/app/ml/parser/{base,extract,structured}.py`,
`backend/app/services/resume_service.py` (originally split between service +
`app/workers/tasks/resume.py`, merged in the pivot — see below),
`backend/app/repositories/{resume,candidate,skill}.py`,
`backend/app/api/v1/routers/{resumes,candidates}.py`,
`backend/app/api/v1/schemas/resume.py`,
`backend/alembic/versions/d59c71842e29_resumes_candidates_skills.py`.

**Bug found and fixed (during this milestone, still relevant):** the
storage key was built from `resume.id` before the ORM object was flushed
(`mapped_column(default=uuid.uuid4)` only resolves at flush time) — fixed
by explicitly generating `id=uuid.uuid4()` when constructing `Resume(...)`.

**Commit:** `524532d`.

### M3 — Semantic Search
**Implemented:** `Embedder` abstraction (`SentenceTransformerEmbedder` +
`FakeEmbedder`). Dual-dialect `EmbeddingVector` column type. `Job`,
`JobEmbedding`, `ResumeEmbedding` models + migration with native pgvector
columns and HNSW indexes. Resume worker task (at the time, still
arq-based) extended to embed full/summary/skills chunks per candidate.
`JobService` (create + embed synchronously — this one was always
synchronous, even before the pivot, since embedding one short JD text is
cheap). `SearchService` + dialect-aware `search_similar()` repository
method. `POST /jobs`, `GET /jobs/{id}`, `POST /search` endpoints.

**Design decisions:** Default embedding model `all-MiniLM-L6-v2` (384-dim,
fast, no prompt prefix) rather than the architecture doc's originally
recommended `bge-base-en-v1.5` — chosen for CI/test speed and simplicity,
consistent with the architecture doc's own fallback guidance ("MiniLM...
for local tests"). **No Model Registry table was built** — models are
versioned via a plain `model_version` string column on each embedding row,
a deliberate scope cut given the "prioritize ML over infra" instruction.
Chunking is multi-granularity but limited to what the M2 heuristic
extraction actually produces: `full`, `summary`, `skills` (no separate
`experience` chunk, since no structured work-history array exists).

**Files:** `backend/app/ml/embedder/{__init__,base,fake,sentence_transformer}.py`,
`backend/app/db/types.py`, `backend/app/models/{job,job_embedding,resume_embedding}.py`,
`backend/app/repositories/{job,resume_embedding}.py`,
`backend/app/services/{job_service,search_service}.py`,
`backend/app/api/v1/routers/{jobs,search}.py`,
`backend/app/api/v1/schemas/{job,search}.py`,
`backend/alembic/versions/7a3f9c21b6de_semantic_search_embeddings.py`.

**Commit:** part of `06d61ae` (M3/M4 combined commit).

### M4 — AI Resume Matching
**Implemented:** `MatchResult` model + migration (simplified — one table,
no `match_runs` batch-tracking wrapper). `MatchService`: transparent
weighted score = `0.5×semantic + 0.3×skill_overlap + 0.2×experience_alignment`
(weights configurable via settings). Skill overlap reuses `SkillDictionary`
against the job's `raw_text`. Experience alignment reuses
`guess_years_experience()` (made public/exported from the M2 parser module)
against the job's `raw_text`, compared to `candidate.years_experience`.
Claude generation provider (real LLM) added behind the existing Generation
Engine — `GENERATION_PROVIDER=claude` + `ANTHROPIC_API_KEY` activates it;
`mock` remains the zero-config default. `POST /match` endpoint, grounding
the LLM prompt in already-computed facts only (score, matched/missing
skills, years) — the LLM never invents facts, only narrates them.

**Design decisions:** `MatchResult` deliberately trimmed from the original
architecture's two-table `match_runs`/`match_results` design to one table
(direct candidate-vs-job match, no batch-run tracking) — a documented scope
simplification. Upsert semantics: re-matching the same job+candidate pair
updates the existing row (unique constraint on `(job_id, candidate_id)`).
LLM explanation failures are caught and produce a deterministic fallback
string rather than failing the whole match request.

**Bug found and fixed (during this milestone):** the pgvector
cosine-distance query (`Column.op("<=>")`) needed an explicit
`return_type=Float` — without it, SQLAlchemy inferred the result column's
type from the left operand (the vector column itself) and tried to decode
a scalar distance float as if it were a vector string, raising
`TypeError: 'float' object is not subscriptable`. Only surfaced when
tested against real Postgres (SQLite tests never exercised this code path).

**Files:** `backend/app/models/match_result.py`,
`backend/app/repositories/match_result.py`,
`backend/app/services/match_service.py`,
`backend/app/ml/generation/providers/claude.py`,
`backend/app/api/v1/routers/match.py`, `backend/app/api/v1/schemas/match.py`,
`backend/alembic/versions/9d4e2a7f1c83_match_results.py`.

**Commit:** part of `06d61ae` (M3/M4 combined commit).

### "The Pivot" — Infrastructure Simplification (⚠️ UNCOMMITTED)
**Implemented:** Complete removal of Docker Compose, Redis, ARQ workers,
MinIO, and the job queue abstraction. Supabase Storage replaces MinIO
(same `put_bytes`/`get_bytes`/`StorageObjectNotFoundError` interface, new
implementation using the official async `supabase-py` client). The
`parse_resume` arq task's logic was **merged into
`ResumeService.upload_and_process()`** — upload, storage write, text
extraction, OCR, structured extraction, embedding, and persistence all
happen synchronously in one request/session, with no separate worker
process. `POST /api/v1/resumes` now returns `200` (was `202 Accepted`).
Config, health checks (`/ready` no longer pings anything but the database),
and rate limiting simplified accordingly. Vercel deployment config added
(`backend/vercel.json`, `backend/api/index.py`, `backend/requirements.txt`,
`backend/.vercelignore`). Frontend's Docker-era `output: "standalone"`
Next.js config setting removed (irrelevant/counterproductive on Vercel).
README.md completely rewritten for the new architecture, including a full
deployment walkthrough. `docs/ARCHITECTURE.md` given a prominent
"superseded" banner at the top pointing to the README, rest of the
700+-line document left as historical record (not rewritten).

**Design decisions:** Synchronous flow accepted as the right trade for a
portfolio demo (no infra to provision/manage/pay for). Two separate Vercel
projects (not a monorepo rewrite/build-config trick) — simplest, most
standard pattern for a Next.js + separate API repo on Vercel.
`requirements.txt` introduced alongside `pyproject.toml` specifically
because Vercel's Python builder expects it — documented as needing manual
sync, a deliberate small duplication accepted for deployability.

**Bug found and fixed (during this pivot, critical):** when merging the
worker logic into the synchronous service, the resume row was only
`flush()`ed (not `commit()`ed) before the parse phase began. If parsing
then failed and called `session.rollback()`, the rollback would undo the
**resume row's own INSERT** (since it was never durably committed), leaving
the ORM's identity map out of sync with the database — the subsequent
`_mark_failed()` UPDATE would silently affect zero rows, losing the
failure record entirely. **Fixed** by committing the "parsing" checkpoint
(`resume.status = STATUS_PARSING; await session.commit()`) *before*
attempting the parse/embed logic, exactly mirroring what the original
worker task did in its own separate transaction.

**Second bug found and fixed (in the RBAC/skills seed migrations, only
surfaces against real Postgres):** the `sa.table()`/`sa.column()` helper
definitions used for `op.bulk_insert()` in the M1 and M2 migrations declared
`created_at`/`updated_at` as bare `sa.DateTime` (no `timezone=True`), while
the actual `op.create_table()` DDL correctly used
`sa.DateTime(timezone=True)`. This mismatch caused asyncpg to reject the
tz-aware Python `datetime` values being bound as `TIMESTAMP WITHOUT TIME
ZONE` parameters (`asyncpg.exceptions.DataError: can't subtract
offset-naive and offset-aware datetimes`) — only on real Postgres, since
SQLite doesn't distinguish tz-aware/naive at all. **Fixed** by changing both
migrations' seed-helper `sa.column("created_at"/"updated_at", sa.DateTime)`
to `sa.DateTime(timezone=True)`.

**Files:** see §18 (Modified Files) for the complete list — this section is
summarized there in full because it's the most recent and highest-priority
work to review.

**Commit:** **NONE YET — this is the #1 pending task.**

---

## 4. Current Features

Exhaustive list of what works today (verified via automated tests and/or
live Postgres E2E scripts in this session):

1. User registration (creates a new organization + first admin user)
2. Login (email + password, Argon2id verification)
3. JWT access token issuance (15 min default TTL)
4. Refresh token rotation with reuse/theft detection (family revocation)
5. Logout (revokes the refresh token family)
6. `GET /auth/me` — current user info (roles, permissions)
7. RBAC permission enforcement on every protected endpoint
8. Rate limiting on auth endpoints (in-process memory, `10/minute` default)
9. Security response headers (X-Content-Type-Options, X-Frame-Options, etc.)
10. CORS configured via `CORS_ORIGINS`
11. Liveness probe (`/health`)
12. Readiness probe (`/ready`) — checks database connectivity
13. Prometheus metrics endpoint (`/metrics`)
14. Trace-ID propagation (inbound header honored, stamped on every log line
    and response)
15. Resume upload (PDF, DOCX, TXT, PNG, JPG, JPEG) — **synchronous**
16. File-type validation (rejects unsupported extensions, 415)
17. File-size validation (rejects >10MB by default, 413)
18. File-hash-based upload deduplication (idempotent re-upload)
19. PDF text extraction (PyMuPDF), sparse-text-layer OCR fallback (pytesseract)
20. DOCX text extraction (python-docx)
21. TXT decoding
22. Direct image OCR (PNG/JPG/JPEG)
23. Heuristic structured extraction: full name guess, email regex, phone
    regex, years-of-experience regex, first-3-lines summary
24. Dictionary-based skill matching with evidence snippets (48 seeded skills)
25. Parse-confidence scoring (heuristic, penalizes OCR usage, rewards
    email/name/skill-count signals)
26. Candidate record creation/update from parsed resume
27. Resume status tracking (`uploaded`/`parsing`/`parsed`/`failed`) with
    error messages on failure
28. Candidate retrieval by ID (org-scoped)
29. Resume status retrieval by ID (org-scoped)
30. Multi-granularity resume embedding (full/summary/skills chunks) via
    Sentence-Transformers, generated synchronously on upload
31. Job description creation with immediate embedding
32. Job retrieval by ID (org-scoped)
33. Semantic search: rank all candidates in an org by cosine similarity to
    a job description, using native pgvector `<=>` operator + HNSW index
    (falls back to Python brute-force cosine on non-Postgres dialects, i.e.
    tests only)
34. Search results scoped to the caller's organization (no cross-tenant leakage)
35. AI resume matching: computes overall/semantic/skill/experience scores
36. Skill overlap computation (matched + missing skills lists)
37. Experience alignment scoring (candidate years vs. job's required years,
    extracted via regex from job text)
38. LLM-generated match explanation, grounded in the computed facts (Mock
    provider by default; real Claude if configured)
39. Match result upsert (re-matching the same pair updates, doesn't duplicate)
40. Audit logging of security-relevant events (register, login success/fail,
    logout, token refresh, token reuse detection, resume parse
    success/failure)
41. Frontend: landing page showing live backend health
42. Frontend: login form
43. Frontend: protected dashboard shell showing the logged-in user's roles/permissions
44. Frontend: silent session restore on page reload via the refresh cookie

**NOT implemented in the frontend:** any UI for uploading resumes, creating
jobs, running searches, or viewing match results. These are fully
functional via the API only.

---

## 5. Database Schema

All tables use a UUID primary key (`id`, `uuid.uuid4` default) unless noted.
Most have `created_at`/`updated_at` (`TimestampMixin`); embedding tables and
`candidate_skills` have only `created_at` (or none, for the association
tables).

| Table | Key columns | Relationships |
|---|---|---|
| `organizations` | name, slug (unique) | 1→N users, resumes, candidates, jobs, match_results |
| `users` | org_id (FK), email (unique), password_hash, is_active | N→1 organizations; N↔N roles; 1→1 profile, preferences |
| `profiles` | user_id (FK unique), full_name, title, avatar_url, timezone | 1→1 users |
| `preferences` | user_id (FK unique), theme, locale, email_notifications | 1→1 users |
| `roles` | name (unique), description, is_system | N↔N permissions; N↔N users |
| `permissions` | code (unique), description | N↔N roles |
| `role_permissions` | role_id, permission_id (composite PK, no surrogate id) | association table |
| `user_roles` | user_id, role_id (composite PK) | association table |
| `refresh_tokens` | user_id (FK), family_id, token_hash (unique), expires_at, revoked_at, replaced_by | N→1 users |
| `audit_logs` | user_id (FK nullable), org_id (nullable), action, entity_type, entity_id, event_metadata (JSON) | N→1 users (nullable) |
| `skills` | canonical_name (unique), aliases (JSON list[str]), category | N↔N candidates via candidate_skills |
| `resumes` | org_id (FK), uploaded_by (FK users, nullable), original_filename, storage_key, mime_type, file_hash (indexed), status, raw_text, error_message | 1→1 candidate |
| `candidates` | resume_id (FK unique), org_id (FK, indexed), full_name, email, phone, location, years_experience, current_title, seniority, summary, structured (JSON), parse_confidence | 1→1 resume; 1→N candidate_skills; 1→N resume_embeddings; 1→N match_results |
| `candidate_skills` | candidate_id + skill_id (composite PK), proficiency, evidence, source | N→1 candidates, N→1 skills |
| `jobs` | org_id (FK, indexed), created_by (FK users, nullable), title, raw_text | 1→N job_embeddings; 1→N match_results |
| `job_embeddings` | job_id (FK, indexed), chunk_type, content, embedding (vector(384) / JSON), model_version | N→1 jobs |
| `resume_embeddings` | candidate_id (FK, indexed), chunk_type, content, embedding (vector(384) / JSON), model_version | N→1 candidates |
| `match_results` | org_id (FK, indexed), job_id (FK, indexed), candidate_id (FK, indexed), overall_score, semantic_score, skill_score, experience_score, matched_skills (JSON), missing_skills (JSON), candidate_years, required_years, explanation, explanation_model, explanation_metadata (JSON); UNIQUE(job_id, candidate_id) | N→1 jobs, N→1 candidates |

**Migrations (apply in this order, `alembic upgrade head` runs all):**

1. `304ea7613462_identity_and_auth.py` — creates organizations, permissions,
   roles, role_permissions, users, audit_logs, preferences, profiles,
   refresh_tokens, user_roles. Seeds **10 permissions**
   (`candidates:read`, `candidates:write`, `jobs:read`, `jobs:write`,
   `reports:read`, `reports:generate`, `search:execute`, `users:read`,
   `users:manage`, `org:manage`) and **2 roles** (`admin` = all 10,
   `recruiter` = all except `users:manage`/`org:manage`).
2. `d59c71842e29_resumes_candidates_skills.py` — creates skills, resumes,
   candidates, candidate_skills. Seeds **48 skills** across categories
   (language, framework, ml, database, devops, tools, architecture,
   methodology, soft-skill).
3. `7a3f9c21b6de_semantic_search_embeddings.py` — creates jobs,
   job_embeddings, resume_embeddings with **native pgvector `vector(384)`
   columns** and **HNSW indexes** (`vector_cosine_ops`). Defensively runs
   `CREATE EXTENSION IF NOT EXISTS vector`. **This migration is
   Postgres-only** — it imports `pgvector.sqlalchemy.Vector` directly and
   will fail if ever run against SQLite (this is fine; migrations never
   target SQLite in this project — tests use `Base.metadata.create_all`
   instead, which goes through the dialect-aware `EmbeddingVector` type).
4. `9d4e2a7f1c83_match_results.py` — creates match_results.

All 4 migrations have been verified to `upgrade`/`downgrade` cleanly
against a real Postgres+pgvector instance in this session (round-trip
tested multiple times).

---

## 6. API

Base path for all versioned endpoints: `/api/v1`. Unversioned:
`/health`, `/ready`, `/metrics`.

All successful responses are wrapped in an envelope: `{"data": <payload>,
"meta": {"trace_id": "..."}}`. Errors are RFC 9457 `problem+json`:
`{"type", "title", "status", "detail", "code", "instance"}`.

### Auth (`/api/v1/auth`)

| Method | Path | Request | Response | Purpose |
|---|---|---|---|---|
| POST | `/register` | `{email, password, full_name, organization_name}` | `201` `{user, token}` + sets refresh cookie | Create org + first admin user |
| POST | `/login` | `{email, password}` | `200` `{user, token}` + sets refresh cookie | Authenticate |
| POST | `/refresh` | (refresh cookie only) | `200` `{user, token}` + rotates cookie | Rotate access token |
| POST | `/logout` | (refresh cookie only) | `200` `{detail}` + clears cookie | Revoke refresh family |
| GET | `/me` | Bearer token | `200` `UserResponse` | Current user info |

`UserResponse`: `{id, email, org_id, full_name, roles[], permissions[]}`.
`TokenResponse`: `{access_token, token_type: "bearer", expires_in}`.

### Resumes (`/api/v1/resumes`) — requires `candidates:write` (upload) / `candidates:read` (get)

| Method | Path | Request | Response | Purpose |
|---|---|---|---|---|
| POST | `` | multipart `file` upload | **`200`** `ResumeResponse` (status is `parsed` or `failed` — synchronous) | Upload + parse + embed a resume |
| GET | `/{resume_id}` | — | `200` `ResumeResponse`, or `404` | Check resume status |

`ResumeResponse`: `{id, status, original_filename, mime_type, error_message,
candidate_id (nullable), created_at, updated_at}`.

**Note:** the status code changed from `202 Accepted` (old async design) to
`200 OK` (new synchronous design) in the pivot.

### Candidates (`/api/v1/candidates`) — requires `candidates:read`

| Method | Path | Request | Response | Purpose |
|---|---|---|---|---|
| GET | `/{candidate_id}` | — | `200` `CandidateResponse`, or `404` | View a parsed candidate |

`CandidateResponse`: `{id, resume_id, full_name, email, phone, location,
years_experience, current_title, summary, parse_confidence, skills:
[{canonical_name, evidence, source}], created_at}`.

### Jobs (`/api/v1/jobs`) — requires `jobs:write` (create) / `jobs:read` (get)

| Method | Path | Request | Response | Purpose |
|---|---|---|---|---|
| POST | `` | `{title, raw_text}` | `201` `JobResponse` | Create + embed a job description |
| GET | `/{job_id}` | — | `200` `JobResponse`, or `404` | View a job |

`JobResponse`: `{id, title, raw_text, created_at}`.

### Search (`/api/v1/search`) — requires `search:execute`

| Method | Path | Request | Response | Purpose |
|---|---|---|---|---|
| POST | `` | `{job_id, limit? (default 10, max 100)}` | `200` `{job_id, results: [{candidate_id, full_name, current_title, email, score}]}` | Semantic search: rank org's candidates for a job |

Returns `404` if the job doesn't exist or belongs to another org (org
isolation enforced).

### Match (`/api/v1/match`) — requires `reports:generate`

| Method | Path | Request | Response | Purpose |
|---|---|---|---|---|
| POST | `` | `{job_id, candidate_id}` | `200` `MatchResponse` | Compute/update AI match score + explanation |

`MatchResponse`: `{job_id, candidate_id, overall_score, semantic_score,
skill_score, experience_score, matched_skills[], missing_skills[],
candidate_years, required_years, explanation, explanation_model}`.

### Ops (unversioned)

| Method | Path | Response | Purpose |
|---|---|---|---|
| GET | `/health` | `{status, service, version, environment, trace_id}` | Liveness |
| GET | `/ready` | `{status, checks: {database}}`, `503` if unhealthy | Readiness (DB only, post-pivot) |
| GET | `/metrics` | Prometheus text format | Metrics scrape target |

---

## 7. Machine Learning Pipeline

**End-to-end flow (all synchronous, single request):**

```
POST /api/v1/resumes (multipart file)
  │
  ▼
1. Validate extension (.pdf/.docx/.txt/.png/.jpg/.jpeg) and size (≤10MB)
  │
  ▼
2. SHA-256 hash the bytes; check for an existing resume with the same hash
   in this org — if status=parsed, return it unchanged (idempotent).
  │
  ▼
3. Upload raw bytes to Supabase Storage (key: resumes/{org_id}/{resume_id}{ext})
  │
  ▼
4. Create/update the `resumes` row (status=parsing), COMMIT
   (checkpoint — survives a rollback if parsing fails)
  │
  ▼
5. Extract text (app/ml/parser/extract.py::extract_text):
     - PDF: PyMuPDF page.get_text(); if a page's text is sparse
       (<20 chars), render it to an image and OCR it (pytesseract)
     - DOCX: python-docx paragraph text
     - TXT: UTF-8 decode
     - PNG/JPG/JPEG: direct OCR
  │
  ▼
6. Structured extraction (app/ml/parser/structured.py::extract_structured):
     - Regex: email, phone, years-of-experience ("N years")
     - Heuristic: first short alpha-only line = candidate name guess
     - SkillDictionary.match(text): longest-alias-first, word-boundary
       regex match against the 48-skill dictionary, with evidence snippets
     - Confidence score: base 0.3, +0.2 email, +0.15 name, +0.2/+0.1 skills,
       +0.05 years, −0.15 if OCR was used; clamped [0,1]
  │
  ▼
7. Create/update `candidates` row + `candidate_skills` rows (matched skills
   only, source="extracted"). FLUSH (need candidate.id for FK).
  │
  ▼
8. Embed chunks (app/ml/embedder via get_embedder()):
     - "full" chunk = entire extracted text
     - "summary" chunk = first 3 lines (if present)
     - "skills" chunk = comma-joined matched skill names (if any)
     - SentenceTransformerEmbedder.embed() -> list[list[float]] (384-dim,
       L2-normalized) via asyncio.to_thread
  │
  ▼
9. Replace all `resume_embeddings` rows for this candidate (delete + insert)
  │
  ▼
10. resume.status=parsed, raw_text saved, audit log written, COMMIT
    (any exception at steps 5-9 → rollback the parse-phase writes only,
    resume.status=failed with truncated error message, COMMIT)
  │
  ▼
Response: 200 {resume, candidate_id}
```

**Job description flow** (`POST /api/v1/jobs`):
```
Create Job row → embed raw_text as a single "full" chunk (same embedder) →
persist Job + JobEmbedding → COMMIT → return 201
```
No OCR/structured-extraction pipeline for jobs — skills/years are extracted
on-the-fly at match/search time by reusing the resume parser's
`SkillDictionary`/`guess_years_experience()` against the job's `raw_text`
(no `job_skills` table, no separate JD parsing pipeline — a deliberate scope
simplification).

**Semantic search flow** (`POST /api/v1/search`):
```
Look up job's "full" JobEmbedding vector
  → ResumeEmbeddingRepository.search_similar(org_id, vector, chunk_type="full", limit)
      - Postgres: SELECT candidate_id, embedding <=> :vector AS distance
                  FROM resume_embeddings JOIN candidates ...
                  WHERE org_id=... AND chunk_type='full'
                  ORDER BY distance LIMIT :limit
                  (score = 1 - distance; native pgvector HNSW-backed)
      - Non-Postgres (tests only): fetch all matching rows, compute
        cosine_similarity() in Python, sort, slice
  → hydrate Candidate rows for the returned IDs (org-scoped)
  → return ranked list with scores
```

**AI matching flow** (`POST /api/v1/match`):
```
Load Job (with embeddings) + Candidate (with embeddings + skills), org-scoped
  → semantic_score = max(0, cosine_similarity(job_full_vec, candidate_full_vec))
  → job_skills = SkillDictionary.match(job.raw_text) [reused parser code]
  → candidate_skills = {cs.skill.canonical_name for cs in candidate.skills}
  → matched = job_skills ∩ candidate_skills; missing = job_skills − candidate_skills
  → skill_score = len(matched) / len(job_skills)  [1.0 if job has no recognized skills]
  → required_years = guess_years_experience(job.raw_text)  [reused parser regex]
  → experience_score:
      - no requirement stated → 1.0
      - requirement stated, candidate years unknown → 0.5
      - both known → clamp(candidate_years / required_years, 0, 1)
  → overall = clamp(0.5·semantic + 0.3·skill + 0.2·experience, 0, 1)
  → LLM explanation:
      prompt = "You are a recruiting assistant... using ONLY the facts
                below — do not invent skills, scores, or experience..."
                + overall_score, semantic_score, matched/missing skills,
                  candidate/required years (all pre-computed, injected as text)
      → GenerationEngine.generate(...) [Mock echoes the prompt; Claude
        produces real prose] → on any exception, falls back to a templated
        string, never fails the request
  → upsert MatchResult (unique on job_id+candidate_id), COMMIT
  → return 200
```

**Libraries/models used:**
- `sentence-transformers` — `all-MiniLM-L6-v2` (384-dim) for embeddings
- `pymupdf` (`fitz`) — PDF text extraction + page rasterization for OCR
- `pytesseract` + system `tesseract-ocr` binary — OCR
- `python-docx` — DOCX text extraction
- `Pillow` — image handling for OCR
- `pgvector` (Python package, `pgvector.sqlalchemy.Vector`) — native
  Postgres vector column type + comparator
- `anthropic` — Claude SDK (real LLM, optional)
- Plain `re` (regex) — email/phone/years-of-experience extraction, no NER
  library used

---

## 8. Repository Structure

```
AI Resume Intelligence Platform/
├── PROJECT_HANDOFF.md          ← this document
├── README.md                   ← rewritten for the new architecture (uncommitted)
├── .env.example                ← Supabase-based template (uncommitted rewrite)
├── docs/
│   ├── ARCHITECTURE.md         ← original design doc, "superseded" banner added (uncommitted)
│   └── adr/
│       ├── 0001-record-architecture-decisions.md
│       └── 0002-authentication-and-csrf-strategy.md
├── .github/workflows/
│   ├── backend-ci.yml          ← ruff, mypy, pytest
│   └── frontend-ci.yml         ← lint, typecheck, build
├── backend/
│   ├── pyproject.toml          ← source of truth for deps (dev install: pip install ".[dev]")
│   ├── requirements.txt        ← NEW, for Vercel (must mirror pyproject.toml manually)
│   ├── vercel.json             ← NEW, Vercel Python runtime config
│   ├── .vercelignore           ← NEW, trims deployed function bundle
│   ├── .env.example            ← Supabase-based template (uncommitted rewrite)
│   ├── api/
│   │   └── index.py            ← NEW, Vercel ASGI entrypoint (from app.main import app)
│   ├── alembic/
│   │   ├── env.py
│   │   └── versions/
│   │       ├── 304ea7613462_identity_and_auth.py
│   │       ├── d59c71842e29_resumes_candidates_skills.py
│   │       ├── 7a3f9c21b6de_semantic_search_embeddings.py
│   │       └── 9d4e2a7f1c83_match_results.py
│   ├── app/
│   │   ├── main.py              ← FastAPI app factory, module-level `app`
│   │   ├── core/
│   │   │   ├── config.py        ← Settings (pydantic-settings), Supabase vars (rewritten)
│   │   │   ├── security.py      ← Argon2, JWT
│   │   │   ├── storage.py       ← Supabase Storage client (rewritten, was MinIO)
│   │   │   ├── rate_limit.py    ← slowapi, in-process memory
│   │   │   ├── logging.py, errors.py, middleware.py
│   │   ├── db/
│   │   │   ├── session.py       ← lazy async engine/sessionmaker
│   │   │   ├── base.py, types.py ← EmbeddingVector dual-dialect type
│   │   ├── models/               ← 18 ORM model files (see §5)
│   │   ├── repositories/         ← one per aggregate, org-scoped base class
│   │   ├── services/
│   │   │   ├── auth_service.py
│   │   │   ├── resume_service.py ← REWRITTEN: merged worker logic, synchronous
│   │   │   ├── job_service.py, search_service.py, match_service.py
│   │   ├── ml/
│   │   │   ├── parser/           ← base.py, extract.py, structured.py
│   │   │   ├── embedder/         ← base.py, fake.py, sentence_transformer.py, __init__.py
│   │   │   ├── generation/       ← base.py, engine.py, providers/{mock,claude}.py
│   │   │   ├── registry/, rag/, eval/, features/, explain/  ← EMPTY placeholders, never implemented
│   │   ├── api/
│   │   │   ├── deps.py           ← get_db, get_current_user, require_permissions, get_generation_engine
│   │   │   ├── health.py         ← rewritten, no Redis check
│   │   │   ├── v1/router.py      ← aggregates all routers
│   │   │   └── v1/routers/       ← auth, resumes, candidates, jobs, search, match
│   │   │   └── v1/schemas/       ← envelope, auth, resume, job, search, match
│   │   ├── observability/        ← trace.py (Trace-ID middleware), metrics.py
│   │   └── workers/               ← ⚠️ DELETED in the pivot (was: __init__.py, main.py, tasks/resume.py)
│   └── tests/
│       ├── conftest.py           ← REWRITTEN: no arq/queue, FakeStorage + FakeEmbedder
│       ├── unit/                 ← security, parser (extract+structured), embedder, db_types
│       └── integration/          ← auth, readiness, resumes, search, match
├── frontend/
│   ├── next.config.ts            ← "output: standalone" REMOVED (uncommitted)
│   ├── .env.example
│   └── src/
│       ├── app/
│       │   ├── page.tsx          ← landing, shows backend health
│       │   ├── (auth)/login/page.tsx
│       │   └── (dashboard)/{layout,dashboard/page}.tsx
│       ├── lib/{api/client.ts, auth/context.tsx, utils.ts}
│       └── components/{providers.tsx, ui/, features/}
```

**Deleted directories/files (uncommitted deletions):**
`docker-compose.yml`, `docker-compose.override.yml`, `backend/Dockerfile`,
`backend/.dockerignore`, `frontend/Dockerfile`, `frontend/.dockerignore`,
`docker/` (entire dir incl. `docker/postgres/init.sql`), `backend/app/workers/`
(entire dir), `backend/app/core/queue.py`.

---

## 9. Environment Variables

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `DATABASE_URL` | yes | (dev placeholder) | Async Postgres DSN (asyncpg driver). Supabase transaction pooler (port 6543) recommended for serverless. |
| `SUPABASE_URL` | yes | `""` | Supabase project URL, used by the storage client |
| `SUPABASE_ANON_KEY` | yes | `""` | Supabase anon/public key (fallback if service role key unset) |
| `SUPABASE_SERVICE_ROLE_KEY` | yes | `""` | Server-side key, bypasses RLS — used preferentially for storage ops. NEVER expose to browser. |
| `SUPABASE_STORAGE_BUCKET` | no | `"resumes"` | Bucket name for resume uploads |
| `ENVIRONMENT` | no | `"development"` | `"production"` toggles JSON log output |
| `LOG_LEVEL` | no | `"INFO"` | structlog level |
| `MAX_UPLOAD_SIZE_MB` | no | `10` | Resume upload size limit |
| `OCR_MIN_CHARS_PER_PAGE` | no | `20` | Below this per-page char count, trigger OCR fallback |
| `GENERATION_PROVIDER` | no | `"mock"` | `"mock"` or `"claude"` |
| `ANTHROPIC_API_KEY` | only if `claude` | `""` | Anthropic API key |
| `ANTHROPIC_MODEL` | no | `"claude-sonnet-4-5"` | Claude model name |
| `EMBEDDING_PROVIDER` | no | `"sentence-transformers"` | `"sentence-transformers"` or `"fake"` |
| `EMBEDDING_MODEL` | no | `"all-MiniLM-L6-v2"` | HuggingFace model name |
| `EMBEDDING_DIMENSION` | no | `384` | MUST match the model's real output dim |
| `SEARCH_DEFAULT_LIMIT` | no | `10` | (currently unused by the search endpoint, which has its own default) |
| `MATCH_SEMANTIC_WEIGHT` | no | `0.5` | Match score weighting |
| `MATCH_SKILL_WEIGHT` | no | `0.3` | Match score weighting |
| `MATCH_EXPERIENCE_WEIGHT` | no | `0.2` | Match score weighting |
| `CORS_ORIGINS` | yes | `"http://localhost:3000"` | Comma-separated allowed origins |
| `JWT_SECRET` | yes (32+ bytes in prod) | insecure dev default | Access-token signing secret |
| `JWT_ALGORITHM` | no | `"HS256"` | JWT algorithm |
| `ACCESS_TOKEN_TTL_MINUTES` | no | `15` | Access token lifetime |
| `REFRESH_TOKEN_TTL_DAYS` | no | `7` | Refresh token lifetime |
| `REFRESH_COOKIE_NAME` | no | `"tip_refresh"` | Cookie name |
| `COOKIE_SECURE` | no | `False` | Set `True` behind HTTPS in prod |
| `COOKIE_DOMAIN` | no | `None` | Cookie domain scope |
| `COOKIE_SAMESITE` | no | `"strict"` | Cookie SameSite policy |
| `RATE_LIMIT_STORAGE_URI` | no | `"memory://"` | slowapi backend (always memory now — no Redis) |
| `RATE_LIMIT_AUTH` | no | `"10/minute"` | Auth endpoint rate limit |
| `NEXT_PUBLIC_API_BASE_URL` | yes (frontend) | `"http://localhost:8000"` | Backend URL the browser calls |

**Removed in the pivot** (do not use): `REDIS_URL`, `MINIO_ENDPOINT`,
`MINIO_ACCESS_KEY`, `MINIO_SECRET_KEY`, `MINIO_BUCKET`, `MINIO_SECURE`.

Templates: `.env.example` (root, both backend+frontend vars),
`backend/.env.example` (backend-only), `frontend/.env.example`.

---

## 10. Dependencies

### Backend (`backend/pyproject.toml` — also mirrored in `backend/requirements.txt` for Vercel)

| Package | Why |
|---|---|
| `fastapi` | Web framework |
| `uvicorn[standard]` | ASGI server (local dev) |
| `pydantic[email]` | Data validation, email format validation |
| `pydantic-settings` | Env-var-based typed config |
| `structlog` | Structured JSON logging |
| `prometheus-client` | `/metrics` endpoint |
| `sqlalchemy[asyncio]` | Async ORM |
| `asyncpg` | Postgres async driver |
| `alembic` | Migrations |
| `argon2-cffi` | Password hashing |
| `pyjwt` | JWT encode/decode |
| `slowapi` | Rate limiting |
| `python-multipart` | Multipart file upload parsing (FastAPI requirement) |
| `supabase` | Supabase Storage (async client) + would-be Postgres project client |
| `pymupdf` | PDF text extraction |
| `python-docx` | DOCX text extraction |
| `pytesseract` | OCR (wraps system tesseract binary) |
| `pillow` | Image handling for OCR |
| `sentence-transformers` | Embeddings (pulls in `torch`, `transformers`) |
| `pgvector` | pgvector SQLAlchemy type + comparator |
| `anthropic` | Claude LLM SDK |

**Dev extras** (`pip install ".[dev]"`): `pytest`, `pytest-asyncio`,
`httpx`, `aiosqlite` (hermetic test DB), `ruff`, `mypy`.

**Removed in the pivot:** `arq`, `redis`, `minio`.

### Frontend (`frontend/package.json`)

| Package | Why |
|---|---|
| `next` (15.1.6) | Framework |
| `react` / `react-dom` (19.0.0) | UI library |
| `clsx` | Conditional class names |
| `tailwind-merge` | Tailwind class merging (shadcn/ui convention) |

**Dev:** `typescript`, `tailwindcss` (3.4.17), `postcss`, `autoprefixer`,
`eslint` (9.18.0), `eslint-config-next`, `@types/*`.

No changes to frontend dependencies during the pivot (only `next.config.ts`
was edited to remove the Docker-era `output: "standalone"` setting).

---

## 11. Configuration

### Docker
**Fully removed.** `docker-compose.yml`, `docker-compose.override.yml`,
both `Dockerfile`s, both `.dockerignore`s, and the entire `docker/`
directory were deleted. No Docker is used anywhere in the current
architecture. (Stale Docker containers from earlier in this session may
still be running on the development machine — see §14 Known Issues.)

### Supabase
Two things needed: a Postgres database (with `pgvector` extension enabled)
and a Storage bucket. See README.md's "1. Supabase setup" section
(rewritten in the pivot) for exact dashboard/SQL steps. Schema is applied
via `alembic upgrade head` pointed at the Supabase `DATABASE_URL` — no
separate hand-written SQL migration file needed (though the extension can
also be enabled manually via `create extension if not exists vector;` in
the Supabase SQL Editor as a fallback/alternative).

### pgvector
Enabled via `CREATE EXTENSION IF NOT EXISTS vector` (run defensively inside
migration `7a3f9c21b6de`, or manually in Supabase's SQL Editor / Extensions
UI). Vector columns are `vector(384)` (native pgvector type, via
`pgvector.sqlalchemy.Vector`). Indexes are HNSW with `vector_cosine_ops`.
Similarity queries use the `<=>` (cosine distance) operator.

### Storage
Supabase Storage, bucket configurable via `SUPABASE_STORAGE_BUCKET`
(default `resumes`), must be created as **private**. Server-side access
uses the `SUPABASE_SERVICE_ROLE_KEY` (bypasses Row Level Security).

### LLM configuration
`GENERATION_PROVIDER=mock` (default, zero external calls, deterministic) or
`GENERATION_PROVIDER=claude` (requires `ANTHROPIC_API_KEY`,
`ANTHROPIC_MODEL` optional, default `claude-sonnet-4-5`).

### Embedding configuration
`EMBEDDING_PROVIDER=sentence-transformers` (default, real model,
`EMBEDDING_MODEL`/`EMBEDDING_DIMENSION` configurable) or
`EMBEDDING_PROVIDER=fake` (deterministic, offline, used by tests — not
intended for production use, would produce meaningless search results if
used in prod since it's a hashing trick, not a real semantic model).

---

## 12. Tests

### Unit tests (`backend/tests/unit/`)
- `test_security.py` — Argon2 hashing, JWT create/decode, tampered-token
  rejection, refresh-token hash determinism.
- `test_parser_extract.py` — PDF text-layer extraction, PDF OCR fallback
  (real tesseract invocation on generated fixture images), DOCX, TXT, image
  OCR, unsupported-extension error.
- `test_parser_structured.py` — email/phone/name/years extraction, skill
  dictionary matching (aliases, case-insensitivity, substring
  false-positive avoidance), confidence scoring (OCR penalty, signal boosts).
- `test_embedder.py` — `FakeEmbedder` determinism, vector normalization,
  vocabulary-overlap-tracks-similarity property, `cosine_similarity` util
  (identical/orthogonal/zero-vector cases).
- `test_db_types.py` — `EmbeddingVector` round-trips correctly on SQLite
  (JSON fallback path only — the pgvector path is verified live, not in
  this hermetic test).

### Integration tests (`backend/tests/integration/`)
- `test_auth.py` — register/login/refresh/logout/reuse-detection/me, full
  cookie-attribute assertions.
- `test_readiness.py` — `/ready` returns `200` with `{"database": "ok"}`
  when the DB is reachable (rewritten in the pivot — no more Redis case).
- `test_resumes.py` — upload→parse→candidate (full pipeline, **now
  asserts `200` not `202`**), status retrieval, 404, auth-required,
  unsupported-type (415), oversized (413), idempotent re-upload (rewritten
  in the pivot — no more queue/enqueued assertions).
- `test_search.py` — job creation embeds, search ranks the relevant resume
  first, org isolation (404 across orgs), permission requirement.
- `test_match.py` — score/skill-overlap/explanation computation, idempotent
  upsert, 404 for unknown job, permission requirement.

### Test infrastructure (`backend/tests/conftest.py`, rewritten in the pivot)
- In-memory SQLite (`StaticPool`, single shared connection) built via
  `Base.metadata.create_all` — **not** via Alembic migrations.
- `FakeStorage` (in-memory dict) monkeypatched over `app.core.storage.{put_bytes,get_bytes}`.
- `FakeEmbedder` monkeypatched over `get_embedder` at **both** import sites
  that resolve it directly: `app.services.resume_service` and
  `app.services.job_service`.
- `get_generation_engine`/Mock provider used as-is (already the zero-config
  default — no patching needed).
- RBAC (10 permissions, 2 roles) and 7 test skills seeded per-test.
- Rate limiter globally disabled (`limiter.enabled = False`) for
  deterministic tests.
- **No more `InlineQueue` class or arq/worker patching** — removed in the
  pivot since there's no queue anymore; the synchronous service call IS the
  test path.

### Current test status (as of the last run in this session)
- **52 tests passing**, 0 failing (was 53 before the pivot; one Redis-down
  readiness test was removed since there's no Redis to go down).
- `ruff check .` — clean.
- `ruff format --check .` — clean.
- `mypy app` (strict mode) — clean, 92 source files.
- **Live verification against real Postgres+pgvector** (Docker container,
  not Supabase) performed multiple times throughout the session — most
  recently confirmed the full synchronous flow (register → upload_and_process
  → idempotent re-upload → candidate correctness → job creation → search
  ranking → match scoring) produces correct results, matching hand-computed
  expected values.
- **NOT verified:** an HTTP-level (live uvicorn server) check of the
  synchronous flow was started (test data truncated in the real Postgres
  DB) but the actual server-driven check was **interrupted before running**
  when the context-limit warning arrived. This should be the first thing
  the next session does if further verification is wanted, though the
  service-layer verification already gives high confidence.
- **NOT tested at all:** anything against a real Supabase project or a real
  Vercel deployment (no credentials available in this environment).

---

## 13. Important Design Decisions

1. **Modular monolith, not microservices** — established at M0, unchanged
   throughout. Clean module boundaries (api → services → repositories →
   models) so components *could* be extracted later, without doing so
   prematurely.
2. **Response envelope** `{data, meta: {trace_id}}` for all success
   responses; errors are RFC 9457 `problem+json`.
3. **JWT access (in-memory client-side) + rotating refresh (httpOnly
   SameSite=strict cookie)** — chosen for XSS/CSRF resistance without a
   server-side session store. Refresh reuse triggers family-wide revocation
   (theft response).
4. **Argon2id** for password hashing (not bcrypt) — modern default.
5. **Cross-dialect `EmbeddingVector` type** — native pgvector on Postgres,
   JSON fallback on SQLite — lets the same ORM model definitions serve both
   production (Postgres via Alembic) and hermetic tests (SQLite via
   `create_all`), without ever running Alembic against SQLite.
6. **Lazy singletons everywhere** — `get_settings()` (`lru_cache`),
   `get_engine()`/`get_sessionmaker()`, `get_embedder()`,
   `get_generation_engine()` — nothing expensive happens at import time;
   this is what makes hermetic testing and serverless cold-starts both
   practical.
7. **Provider-agnostic Generation Engine** (`GenerationProvider` Protocol +
   registry dict) — `mock` is always the safe zero-config default; `claude`
   is a real, working second implementation, added specifically to make the
   "LLM integration" portfolio claim genuine rather than aspirational.
8. **Provider-agnostic Embedder** — same pattern; `FakeEmbedder` uses a
   hashing-trick bag-of-words (not pure random hashing) so it's still
   *meaningfully* testable (vocabulary overlap → higher similarity), while
   remaining 100% offline/deterministic.
9. **LLM explanations are strictly grounded** — the LLM is only ever asked
   to narrate pre-computed facts (scores, matched/missing skills, years); it
   is never the source of the facts themselves. This is a load-bearing
   design principle carried from the very first architecture document
   through every milestone.
10. **Match score formula is a transparent weighted sum**
    (`0.5·semantic + 0.3·skill + 0.2·experience`), not a black-box model —
    explainability was treated as a first-class product requirement, not
    an afterthought.
11. **Skill/JD extraction code is shared** — `SkillDictionary.match()` and
    `guess_years_experience()` are used verbatim for both resumes and job
    descriptions. No parallel JD-parsing pipeline was built.
12. **Deliberately-skipped infrastructure** (per explicit "prioritize ML
    over infra" instruction mid-project): no Model Registry DB table (model
    identity is just a `model_version` string column), no Feature Store, no
    Prompt Registry, no Evaluation Framework, no RAG-pipeline
    infrastructure, no Observability DB table. The `app/ml/{registry,rag,
    eval,features,explain}/` packages exist as empty placeholders with
    explanatory docstrings, not as built features.
13. **`MatchResult` simplified to one table** (not the original
    `match_runs`+`match_results` two-table batch-tracking design) — direct
    candidate-vs-job matches only, computed on demand.
14. **`Job` model trimmed** — no `job_skills` table, no structured JD
    parsing; skills/years are derived on the fly from `raw_text` by reusing
    resume-parser code.
15. **Idempotent upload via file-hash dedup** — re-uploading identical
    bytes returns the existing (already-`parsed`) record without
    reprocessing; a previously-`failed` upload is retried.
16. **Explicit `id=uuid.uuid4()` at construction time**, not relying on the
    ORM column default (which only resolves at flush) — required for
    correctness whenever the id is needed *before* the first flush (e.g.
    building a storage key).
17. **Commit-before-risky-work checkpointing** — the "parsing" status
    transition is committed *before* the parse/embed logic runs, so that a
    failure's `rollback()` can't undo the resume row's own existence (fixed
    a real bug — see §3 pivot section and §14).
18. **Dialect-aware vector search** — native pgvector `<=>` operator (with
    explicit `return_type=Float`) in production; Python brute-force cosine
    fallback only for SQLite-backed tests. The fallback path is clearly
    documented as test-only, not a "real" implementation choice.
19. **THE PIVOT: synchronous over asynchronous, infra-minimal over
    scalable** — explicitly re-prioritized by the user mid-project. Redis,
    ARQ, MinIO, Docker Compose all removed. Everything now happens in one
    request. This is the single biggest architectural decision in the
    project's history and is treated as final/current, not provisional.
20. **Two separate Vercel projects** (not a monorepo build trick) for
    frontend and backend — simplest standard pattern, avoids fighting
    Vercel's build system.
21. **`requirements.txt` alongside `pyproject.toml`** — accepted
    duplication because Vercel's Python builder needs it; documented as
    requiring manual sync.
22. **The sentence-transformers/Vercel size-limit risk was surfaced, not
    hidden** — the README explicitly documents this as a known trade-off
    with a mitigation path (swap the `Embedder` implementation), rather
    than silently claiming the deployment will definitely work.

---

## 14. Known Issues

### Bugs found and FIXED during this session (documented for institutional memory)
1. **Resume storage-key collision** (M2-era): `resume.id` was read before
   the first `flush()`, so two uploads in the same session/transaction both
   computed the same (`None`-based) storage key and silently overwrote each
   other's file. Fixed by explicit `id=uuid.uuid4()` at `Resume(...)`
   construction.
2. **pgvector scalar/vector type confusion**: `Column.op("<=>")` without an
   explicit `return_type=Float` caused SQLAlchemy to decode the resulting
   scalar distance value using the *column's* vector type, crashing with
   `TypeError: 'float' object is not subscriptable`. Fixed by adding
   `return_type=Float` to the `.op()` call in
   `ResumeEmbeddingRepository._search_postgres`.
3. **Timezone-naive seed-migration bulk_insert helper columns**: the
   `sa.table()`/`sa.column()` helpers used for `op.bulk_insert()` in the M1
   and M2 migrations declared `created_at`/`updated_at` as bare
   `sa.DateTime` instead of `sa.DateTime(timezone=True)`, causing an
   asyncpg `DataError` when seeding against real Postgres (never caught by
   SQLite tests). Fixed in both migration files.
4. **Rollback-wipes-the-resume-row bug** (found during the pivot): merging
   the worker's parse logic into the synchronous service initially only
   `flush()`ed (not `commit()`ed) the resume row before starting the risky
   parse phase, so a failure's `rollback()` would silently undo the resume
   row's own insert. Fixed by committing the "parsing" checkpoint first.

### Open issues / not yet resolved
1. **⚠️ The entire pivot is uncommitted.** Top priority for the next session.
2. **HTTP-level (live uvicorn) verification of the synchronous flow was
   interrupted** before running — was in progress (test data truncated,
   server start not yet issued) when the context-limit warning arrived.
   Service-layer verification (calling `ResumeService`/`SearchService`/
   `MatchService` directly against real Postgres) was completed and passed,
   giving reasonably high confidence, but the actual HTTP request/response
   cycle through FastAPI's routing/dependency layer for the synchronous
   flow was not re-confirmed live (though it IS covered by the 52 passing
   hermetic integration tests using the `api` fixture, which does exercise
   the full ASGI request path — just against SQLite, not Postgres).
3. **Stale Docker containers may still be running** on the development
   machine (`airesumeintelligenceplatform-{backend,worker,postgres,redis,
   minio}-1`) from earlier in the session, now orphaned since
   `docker-compose.yml` was deleted. `docker compose down` won't work
   without the compose file; they'd need `docker stop`/`docker rm` by name,
   or the user can recreate a minimal compose file just to tear them down.
   Not touched in this session per the "don't take destructive action
   without being asked" safety guideline — flagging for the user/next
   session to clean up manually.
4. **`requirements.txt` has no automated sync with `pyproject.toml`** — if
   a dependency is added/changed in one, it must be manually mirrored in
   the other, or Vercel deployments will use stale/wrong dependencies.
5. **No real Supabase or Vercel testing performed** — everything Supabase/
   Vercel-shaped (storage client, vercel.json, requirements.txt,
   api/index.py) was written correctly per each platform's documented
   conventions and verified by code inspection + the `supabase-py` package's
   actual installed API surface, but never exercised against a live
   Supabase project or an actual Vercel deployment.
6. **`app/db/session.py` has a dead `get_session()` function** — duplicated
   by `app/api/deps.py::get_db`, unused anywhere, pre-existing since M0.
   Noted but not cleaned up (out of scope for the pivot).
7. **No frontend UI for M2–M4 features** — resumes, jobs, search, and match
   are fully functional via the API but have zero corresponding UI. If a
   portfolio demo needs to be *seen* working (not just curl'd), frontend
   work is required.
8. **In-memory rate limiting doesn't persist across serverless cold
   starts/instances** — acceptable and documented for a demo, but not a
   "real" rate limit on Vercel (each function invocation may be a fresh
   process). No Redis-backed alternative exists anymore by design.
9. **`EMBEDDING_DIMENSION` is a manually-maintained config value**, not
   auto-detected from the model — changing `EMBEDDING_MODEL` without also
   updating `EMBEDDING_DIMENSION` (and writing a new migration, per the
   "never mix vector spaces" principle) will silently produce wrong-shaped
   vectors or errors.
10. **Sentence-transformers/torch Vercel function-size risk** — documented
    in the README as a known, unresolved risk with a suggested mitigation
    (swap the Embedder implementation), not a guaranteed-working deployment
    path. Should be validated empirically once a real Vercel account is
    available.

### Intentionally simplified (not bugs — deliberate scope decisions)
- No Model Registry, Feature Store, Prompt Registry, Evaluation Framework,
  RAG-pipeline infra, or Observability DB table (see §13 item 12).
- No LLM-based structured extraction (only regex/dictionary heuristics) —
  deferred since the beginning (M2) to avoid writing Mock-provider garbage
  into real records.
- No job-skills structured table; job skills/years derived on the fly.
- `MatchResult` has no batch-run tracking.
- No "join an existing organization" invite flow — every registration
  creates a brand-new org.
- No background jobs of any kind (the entire point of the pivot).

---

## 15. Deployment Status

**Nothing has been deployed.** This project has only ever run:
1. Locally, against a Docker-hosted Postgres+pgvector container (standing
   in for Supabase during development/verification) and, briefly, a
   Docker-hosted MinIO container (before it was replaced by Supabase
   Storage).
2. Via hermetic pytest fixtures (SQLite, `FakeStorage`, `FakeEmbedder`,
   Mock LLM).

**What's needed before a real deployment:**
1. Commit the pivot work (see §16, #1).
2. Create a real Supabase project (steps documented in README.md §1).
3. Run `alembic upgrade head` against the real Supabase `DATABASE_URL` to
   provision the schema.
4. Create the `resumes` storage bucket in Supabase (private).
5. Create two Vercel projects (backend root=`backend/`, frontend
   root=`frontend/`) and set the environment variables listed in README.md
   §2 / this document's §9.
6. Deploy both. Verify `GET /health` and `GET /ready` on the deployed
   backend, then walk through the manual curl examples in README.md §4
   against the live URL.
7. Watch the backend deployment's function size — if it fails due to the
   `sentence-transformers`/`torch` size limit, that's the documented known
   risk (§13 item 22, §14 item 10) — the mitigation path is swapping the
   `Embedder` implementation for a hosted API behind the existing
   interface, or investigating Vercel's larger-function-size options.

---

## 16. Pending Tasks (priority order)

1. **Commit the uncommitted pivot work.** This is the single most important
   next action. Suggested commit message theme: "refactor: simplify
   infrastructure for ML-portfolio deployment (remove Docker/Redis/ARQ/
   MinIO, add Supabase + synchronous flow + Vercel config)". Review `git
   status` and `git diff` carefully first — there are deletions,
   modifications, and new files across ~25 files (see §18).
2. **Clean up stale Docker containers** on the dev machine (ask the user,
   don't do it unilaterally) — `airesumeintelligenceplatform-{backend,
   worker,postgres,redis,minio}-1`. Note: the `postgres-1` container is
   still useful for local Postgres+pgvector-based verification until a
   real Supabase project exists, so consider keeping just that one running
   (or note that any local Postgres+pgvector works equally well for
   dev/testing — Supabase isn't required for local development, only for
   the deployed/hosted version).
3. **Complete the interrupted HTTP-level live verification** — start
   `uvicorn app.main:app` pointed at the (still-running, or a fresh)
   Postgres container with `EMBEDDING_PROVIDER=fake`,
   `GENERATION_PROVIDER=mock`, and Supabase Storage env vars stubbed/faked
   (or monkeypatched, as in the E2E scripts already written this session),
   and drive the full `POST /api/v1/resumes` → `POST /api/v1/jobs` →
   `POST /api/v1/search` → `POST /api/v1/match` flow via real HTTP
   requests (not direct service calls) to close the loop on "the API
   continues to work, only async behavior was removed." This is optional
   given the strength of existing verification (52 passing integration
   tests already exercise the full ASGI path on SQLite, service-layer
   logic already verified on real Postgres) but would be the most
   complete confirmation.
4. **Verify `requirements.txt` is fully in sync with `pyproject.toml`**
   before any real Vercel deployment attempt (do a line-by-line diff).
5. **Attempt a real Supabase + Vercel deployment** if credentials become
   available, to validate the (currently untested) deployment path,
   especially the sentence-transformers function-size risk.
6. **Consider frontend UI work** for resumes/jobs/search/match if the
   portfolio needs a visual demo rather than an API-only one (currently NOT
   started — significant scope if pursued).
7. **Minor cleanup** (low priority, optional): remove the dead
   `app/db/session.py::get_session()` function.
8. **Consider adding a live Claude API smoke test** (optional) — the
   Claude provider has never been exercised against the real Anthropic API
   in this session (only Mock was used in all automated/live verification),
   since no API key was available.

---

## 17. Recommended Next Steps

**Immediately, in this exact order:**

1. Run `git status` and `git diff --stat` in the repo root to see the full
   uncommitted diff. Cross-reference against §18 of this document to
   confirm nothing unexpected is present.
2. Run the backend test suite one more time (`cd backend && pytest -q`,
   plus `ruff check .`, `ruff format --check .`, `mypy app`) to reconfirm
   green before committing — nothing should have changed since the last
   run in this session (52 passed, all clean), but re-verify before
   trusting it.
3. Commit the pivot as one (or a small number of) well-described commit(s).
   Suggested split: one commit for the infra removal + Supabase/Vercel
   addition + synchronous flow (the bulk of the change), since it's all one
   coherent architectural shift and splitting it further would leave
   intermediate commits in a broken state.
4. Optionally, complete the interrupted HTTP-level live-server verification
   (§16 item 3) for extra confidence — not strictly required given the
   existing test coverage, but cheap and valuable.
5. Decide (ask the user if unclear) whether frontend UI work for the
   ML features is in scope for "done," or whether an API-only backend with
   strong test coverage and a clear README satisfies the portfolio goal.
6. If/when real Supabase and Vercel accounts are available, perform an
   actual deployment following README.md's steps exactly, and treat any
   friction encountered (especially around the sentence-transformers
   function size) as real findings to document/fix.

---

## 18. Modified Files

### Committed (in `06d61ae` and earlier — stable, no further action needed unless bugs are found)
All M0–M4 files as described in §3. Not re-listed here in full; see §3 per-milestone file lists and the git log (`98bc212`, `b0eca99`, `708f985`, `021eee4`, `524532d`, `06d61ae`).

### ⚠️ UNCOMMITTED — the pivot (review and commit these)

**Deleted:**
- `docker-compose.yml`
- `docker-compose.override.yml`
- `backend/Dockerfile`
- `backend/.dockerignore`
- `frontend/Dockerfile`
- `frontend/.dockerignore`
- `docker/` (directory, including `docker/postgres/init.sql`)
- `backend/app/workers/` (directory: `__init__.py`, `main.py`, `tasks/__init__.py`, `tasks/resume.py`)
- `backend/app/core/queue.py`

**Created:**
- `backend/api/index.py` — Vercel ASGI entrypoint
- `backend/vercel.json` — Vercel Python runtime routing config
- `backend/requirements.txt` — Vercel-required dependency list (mirrors pyproject.toml)
- `backend/.vercelignore` — excludes tests/alembic/etc. from the deployed bundle
- `PROJECT_HANDOFF.md` — this document

**Modified:**
- `backend/app/core/storage.py` — completely rewritten, MinIO → Supabase Storage (async `supabase-py` client)
- `backend/app/core/config.py` — removed `redis_url`/`minio_*`, added `supabase_url`/`supabase_anon_key`/`supabase_service_role_key`/`supabase_storage_bucket`
- `backend/app/api/health.py` — removed `ping_redis`, `/ready` checks database only
- `backend/app/api/deps.py` — removed `get_queue`/`JobQueue` import and dependency function
- `backend/app/api/v1/routers/resumes.py` — removed `queue` param, `202`→`200`, calls `upload_and_process` instead of `upload`
- `backend/app/services/resume_service.py` — completely rewritten: merged the deleted worker task's parse/embed logic into a new synchronous `upload_and_process()` method (with `_parse_and_embed`/`_mark_failed` private helpers); includes the commit-before-parse bug fix (§14 #4)
- `backend/app/repositories/resume.py` — removed unused `get_by_id_unscoped` method and its `select` import
- `backend/app/core/rate_limit.py` — docstring update only (no functional change)
- `backend/app/observability/trace.py` — docstring update, removed stale "arq worker jobs" mention
- `backend/app/db/session.py` — docstring note added about Supabase transaction pooler for serverless
- `backend/pyproject.toml` — removed `arq`, `redis`, `minio`; added `supabase>=2.10`
- `backend/tests/conftest.py` — removed `InlineQueue` class and all arq/`resume_task` patching; `FakeStorage` retained; `get_embedder` now patched at `app.services.resume_service` and `app.services.job_service` import sites
- `backend/tests/integration/test_readiness.py` — removed the Redis-down test case, renamed the remaining test
- `backend/tests/integration/test_resumes.py` — `202`→`200` assertions, removed all `api.queue`/enqueued-job assertions
- `frontend/next.config.ts` — removed `output: "standalone"`
- `README.md` — complete rewrite: new architecture diagram, Supabase setup steps, Vercel deployment steps (backend + frontend as separate projects), full environment variable reference table, curl usage examples, updated stack table and repo layout
- `.env.example` (root) — complete rewrite: Supabase vars instead of Docker Postgres/Redis/MinIO vars
- `backend/.env.example` — complete rewrite: same Supabase vars, backend-focused
- `docs/ARCHITECTURE.md` — added a prominent "⚠️ Superseded" banner at the top pointing to README.md; the remaining 700+ lines of the original enterprise-SaaS design document are UNCHANGED (kept as historical record, not deleted or rewritten)

**Not modified but worth knowing about (bug fixes committed earlier in the session, already in `06d61ae`):**
- `backend/alembic/versions/304ea7613462_identity_and_auth.py` — timezone fix in `sa.column()` helpers (bug #3 in §14)
- `backend/alembic/versions/d59c71842e29_resumes_candidates_skills.py` — same timezone fix
- `backend/app/repositories/resume_embedding.py` — `return_type=Float` fix (bug #2 in §14)
- `backend/app/services/resume_service.py` — the `id=uuid.uuid4()` fix (bug #1 in §14) predates the pivot's rewrite of this same file, but the fix is preserved in the pivot's new version too

---

## 19. Executive Summary

**Talent Intelligence Platform** is an ML/NLP portfolio project demonstrating
resume parsing, OCR, Sentence-Transformer embeddings, pgvector semantic
search, and LLM-grounded AI resume/job matching, built with FastAPI +
SQLAlchemy + Alembic on the backend and Next.js on the frontend. It went
through five feature milestones (M0 bootstrap, M1 identity/auth, M2 resume
ingestion/parsing, M3 semantic search, M4 AI matching — all committed to git
across 6 commits) and then a major, currently **uncommitted**, architecture
pivot: the user redefined the project's purpose from "production SaaS" to
"trivially-deployable GitHub portfolio piece," which triggered removing all
infrastructure that existed solely to support asynchronous processing
(Docker Compose, Redis, ARQ background workers, MinIO object storage) and
replacing it with Supabase (Postgres+pgvector, Storage) and Vercel (frontend
+ backend Python runtime hosting). The resume upload pipeline — text
extraction, OCR fallback, structured/skill extraction, embedding generation,
persistence — now runs entirely synchronously inside a single HTTP request,
with no queue or worker process. All ML functionality was preserved
end-to-end; only transport/hosting infrastructure was simplified.

The codebase is a clean modular monolith: `api/` (FastAPI routers + Pydantic
schemas + dependencies) → `services/` (use-case orchestration) →
`repositories/` (org-scoped data access) → `models/` (SQLAlchemy ORM),
plus an `ml/` package holding swappable abstractions for parsing, embedding
(Sentence-Transformers `all-MiniLM-L6-v2`, with a deterministic offline
`FakeEmbedder` for tests), and LLM generation (a provider-agnostic
`GenerationEngine` with a zero-config `Mock` provider and a real `Claude`
provider). Authentication is JWT-access + rotating-refresh-cookie with
reuse/theft detection, backed by RBAC (10 permissions, 2 roles: admin,
recruiter). The database has 18 tables across 4 Alembic migrations,
including native pgvector `vector(384)` columns with HNSW indexes on
`resume_embeddings` and `job_embeddings`, plus a `match_results` table
storing a transparent weighted match score
(`0.5·semantic + 0.3·skill_overlap + 0.2·experience_alignment`) with an
LLM-generated explanation that is strictly grounded in pre-computed facts
(the LLM narrates, never invents).

During this session, extensive live verification was performed against a
real Postgres+pgvector Docker container (standing in for Supabase, which
was never actually available/tested), uncovering and fixing four real bugs
that hermetic SQLite-only tests had missed: a storage-key collision from
reading an ORM-default UUID before flush, a pgvector query decoding a
scalar as a vector due to a missing `return_type=Float`, timezone-naive
columns in two migrations' seed-data bulk-insert helpers causing asyncpg
errors, and — most critically, found while merging the async worker into
the new synchronous flow — a rollback-wipes-the-resume-row bug fixed by
committing a "parsing" checkpoint before attempting the risky parse/embed
work. The full synchronous pipeline (register → upload/parse/embed →
idempotent re-upload → job creation → semantic search ranking → AI match
scoring) was verified correct against real Postgres, with hand-checked
score math. The automated test suite sits at 52 passing tests (unit +
integration, fully hermetic via `FakeStorage`/`FakeEmbedder`/Mock LLM on
SQLite), `ruff` and `mypy --strict` both clean across 92 backend source
files.

**The single most important fact for whoever picks this up next: the
entire infrastructure-pivot (everything described as "the pivot" throughout
this document) is sitting UNCOMMITTED in the git working tree.** The last
commit (`06d61ae`) is on the old Docker/Redis/ARQ/MinIO architecture. Before
any further feature work, the pivot must be reviewed (`git status`/`git
diff`) and committed. After that, the highest-value remaining work is:
optionally completing one interrupted HTTP-level live-server check (low
risk, already well-covered by existing tests); keeping `backend/
requirements.txt` in sync with `backend/pyproject.toml` by hand going
forward; and, when real Supabase/Vercel credentials become available,
performing an actual first deployment to validate the (currently
code-reviewed but never live-tested) Vercel Python runtime configuration —
paying particular attention to the documented risk that
`sentence-transformers`/`torch` may exceed Vercel's serverless function
size limit. No frontend UI exists yet for the resume/job/search/match
features (only auth pages) — whether that's in scope depends on whether the
portfolio needs a visual demo or an API-only backend with strong tests and
documentation is sufficient.
