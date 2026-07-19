# Talent Intelligence Platform — Complete Project Handoff Document

**Audience:** GPT-5, in a brand-new conversation, with zero prior context on
this repository. This document is written as a technical design/handoff
document, not a conversation summary. It is intended to be the **only**
context you need to continue development immediately, without asking the
user for missing information.

**Generated:** during the deployment-planning phase, immediately after the
"infrastructure simplification pivot" was committed and before any live
deployment was attempted. Read this document in full before making any code
change, and re-verify any specific claim against the actual repository state
before acting on it (file paths, line numbers, and exact config values can
drift — treat this document as a map, not a guarantee).

---

# Executive Summary

**Talent Intelligence Platform** (working name; repo folder is
`AI Resume Intelligence Platform`) is a backend-heavy **ML/NLP portfolio
project**. It implements a real, working pipeline for:

- Resume upload and parsing (PDF/DOCX/TXT/image, with OCR fallback)
- Heuristic/dictionary-based structured and skill extraction
- Sentence-Transformer embeddings, stored natively in Postgres via `pgvector`
- Semantic search (cosine similarity, HNSW index)
- Hybrid AI resume-to-job matching (semantic + skill overlap + experience
  alignment), with an LLM-generated explanation grounded strictly in
  pre-computed facts

It is built as a FastAPI (Python 3.12) + SQLAlchemy 2.0 (async) + Alembic
backend, with a minimal Next.js (App Router, TypeScript, Tailwind) frontend
that currently only implements auth/dashboard pages — **no frontend UI
exists yet for resumes, jobs, search, or match** (those features are fully
functional via the API only).

**Current development stage:** all ML/backend feature work (5 milestones,
described below) is complete and committed. The project went through a
major, now-committed architectural pivot away from a Docker/Redis/ARQ/MinIO
"production SaaS" shape toward a minimal, synchronous, Supabase+Vercel
"portfolio deployment" shape. The project is now in the **pre-live-deployment
phase**: a deployment audit has been performed, several deployment-only bug
fixes have been made and are sitting **uncommitted** in the working tree
(see "Current Git Status" below), and no live deployment (real Supabase
project, real Vercel project) has been attempted yet in this environment.

**Current architecture (post-pivot):** FastAPI backend (targeting Vercel's
Python serverless runtime — a deliberately-accepted-risk decision, explained
in detail below), Next.js frontend (Vercel), Supabase Postgres+pgvector
(database), Supabase Storage (file storage). No Docker, no Redis, no message
queue, no background workers anywhere in the current design. Everything
that used to be an async background job (resume parse → OCR → extract →
embed) now happens synchronously inside a single HTTP request.

**Overall status:** functionally complete and well-tested (52 automated
tests passing, `ruff` clean, `mypy --strict` clean, extensive manual
verification against a real Postgres+pgvector Docker container standing in
for Supase). **Never yet deployed or tested against a real Supabase project
or a real Vercel project.** The single biggest open risk is whether the
backend will actually deploy/run correctly on Vercel's Python runtime, given
OCR's system-binary dependency and the size of the `sentence-transformers`/
`torch` dependency chain — this is a **known, user-accepted risk**, not an
oversight (see "Deployment" section).

---

# Project Goal

This project is explicitly **NOT** intended to become a production SaaS. It
was originally scoped that way (see "Completed Work" — M0-M4 were built as a
fairly complete modular-monolith SaaS), but the user explicitly repositioned
it mid-project as:

> A GitHub portfolio piece, demonstrating machine learning engineering
> skills, for use in internship/job applications. NOT a production system.

Its primary purpose is to **demonstrate, in real working code** (not just
described in a README):

- Machine learning engineering fundamentals
- NLP (structured/skill extraction from unstructured text)
- Resume parsing (multi-format: PDF, DOCX, TXT, images)
- OCR (scanned-document fallback)
- Embeddings (Sentence-Transformers)
- Semantic search (cosine similarity over dense vectors)
- Vector databases (pgvector, native Postgres extension, HNSW indexing)
- LLM integration (a real, working Claude integration, not just a mock)

## Architectural decisions driven specifically by this "portfolio, not SaaS" goal

1. **The entire infrastructure pivot** (removing Docker Compose, Redis, ARQ
   background workers, and MinIO; replacing with Supabase + a fully
   synchronous request flow) — the user's exact words were that the project
   needed to be "trivially deployable" for a portfolio, and none of that
   infrastructure exists to serve the ML story; it only existed to support
   horizontal scalability and async processing, which a portfolio demo does
   not need and which makes it much harder for a reviewer (e.g. a hiring
   manager) to spin up or view live.
2. **Synchronous resume processing** (upload → parse → OCR → extract →
   embed all inside one HTTP request/response cycle) was chosen over
   background jobs for the same reason: it removes an entire category of
   infrastructure (queue, worker process, job status polling) that has
   nothing to do with the ML content being showcased.
3. **No LLM-based structured extraction** — only regex/dictionary-based
   heuristic extraction was implemented for resume parsing. This was a
   deliberate scope decision from M2 onward: using a Mock LLM provider (the
   zero-config default) to "extract" structured data from real candidate
   resumes would write meaningless placeholder text into records, which
   would look broken/fake in a portfolio demo. The Generation Engine
   abstraction is still LLM-provider-agnostic and a real Claude provider was
   built (for match explanations, where grounding constraints make Mock vs.
   real LLM output equally valid), but resume/job extraction deliberately
   stayed rule-based.
4. **No Model Registry, Feature Store, Prompt Registry, Evaluation
   Framework, or RAG-pipeline infrastructure** — explicitly skipped per a
   mid-project instruction to "prioritize ML over infra." These exist only
   as empty placeholder packages with explanatory docstrings
   (`app/ml/{registry,rag,eval,features,explain}/`), not as built features.
   This was a deliberate scope cut, not an oversight — the ML *techniques*
   (parsing, embedding, search, matching) are real and complete; the
   surrounding MLOps *infrastructure* was intentionally left unbuilt because
   it doesn't change what's being demonstrated to a reviewer.
5. **`MatchResult` simplified to one table** (not the original architecture
   doc's two-table `match_runs`/`match_results` batch-tracking design) —
   direct candidate-vs-job matches computed on demand, no batch-run history.
   Simpler to demo, same ML content.
6. **Transparent, explainable match scoring** (a fixed weighted sum of
   semantic/skill/experience scores, not a black-box model) was treated as a
   first-class requirement — for a portfolio piece, being able to explain
   *why* a match score is what it is, in the README and in the API response
   itself, is more valuable than a marginally more sophisticated but opaque
   scoring model.
7. **Strictly-grounded LLM explanations** — the LLM is only ever asked to
   *narrate* pre-computed facts (it receives the already-computed score,
   matched/missing skills, and years of experience as text in the prompt,
   and is instructed not to invent anything). This was carried through the
   entire project specifically so the "LLM integration" portfolio claim is
   genuine and defensible in an interview (no hallucinated facts to explain
   away), not just a demo gimmick.
8. **Default embedding model is `all-MiniLM-L6-v2`** (small, fast, 384-dim)
   rather than a larger/more accurate model — chosen for fast CI/local
   iteration and small footprint, consistent with "portfolio project that
   needs to be easy to run," not "production semantic search system."

---

# Repository Structure

```
AI Resume Intelligence Platform/
├── PROJECT_HANDOFF.md          ← this document (the authoritative handoff)
├── README.md                   ← user-facing docs: setup, Supabase config,
│                                  Vercel deployment steps, curl API examples,
│                                  full environment variable reference
├── .env.example                ← root-level env template (Supabase vars)
├── package-lock.json           ← STRAY/accidental file, empty, untracked —
│                                  see "Current Git Status"; not part of the
│                                  project, was likely produced by running
│                                  `npm install` at the repo root by mistake
│                                  instead of inside frontend/
├── docs/
│   ├── ARCHITECTURE.md         ← ORIGINAL enterprise-SaaS design document
│   │                              (700+ lines). Now has a prominent
│   │                              "⚠️ Superseded" banner at the top pointing
│   │                              to README.md. The rest of the document is
│   │                              UNCHANGED — kept as historical record of
│   │                              the pre-pivot architecture. Do not treat
│   │                              its body text as current truth; only the
│   │                              banner is current.
│   └── adr/
│       ├── 0001-record-architecture-decisions.md
│       └── 0002-authentication-and-csrf-strategy.md   ← still fully
│           accurate: describes the JWT-access + rotating-refresh-cookie +
│           reuse-detection design, unaffected by the pivot.
├── .github/workflows/
│   ├── backend-ci.yml          ← ruff, mypy, pytest on every push/PR
│   └── frontend-ci.yml         ← lint, typecheck, build
├── backend/
│   ├── pyproject.toml          ← SOURCE OF TRUTH for backend dependencies
│   │                              and tool config (ruff, mypy, pytest).
│   │                              Local/CI install: `pip install ".[dev]"`.
│   ├── requirements.txt        ← Vercel-specific dependency list. Must be
│   │                              manually kept in sync with
│   │                              [project.dependencies] in pyproject.toml,
│   │                              WITH ONE DELIBERATE, DOCUMENTED EXCEPTION:
│   │                              it pins a CPU-only torch build via
│   │                              `--extra-index-url
│   │                              https://download.pytorch.org/whl/cpu` +
│   │                              `torch>=2.2,<3`, which pyproject.toml does
│   │                              not need (local dev doesn't care about
│   │                              Vercel's function size limit).
│   ├── vercel.json             ← Vercel Python runtime config: routes every
│   │                              path to api/index.py, sets
│   │                              `maxLambdaSize: 250mb`.
│   ├── .vercelignore           ← trims tests/alembic/datasets/prompts/venvs
│   │                              out of the deployed function bundle.
│   ├── .env.example            ← backend-specific env template
│   ├── api/
│   │   └── index.py            ← Vercel ASGI entrypoint: `from app.main
│   │                              import app`. This is the file Vercel's
│   │                              `@vercel/python` builder detects.
│   ├── alembic/
│   │   ├── env.py              ← async Alembic environment, wired to
│   │   │                          `app.core.config.get_settings().database_url`
│   │   │                          and `app.db.base.Base.metadata`.
│   │   └── versions/           ← 4 migrations, described in full in
│   │                              "Database" section below. MUST be applied
│   │                              in filename/revision order via
│   │                              `alembic upgrade head`.
│   ├── app/
│   │   ├── main.py              ← FastAPI app factory (`create_app()`) +
│   │   │                           module-level `app = create_app()` for
│   │   │                           ASGI servers/Vercel to import. Wires
│   │   │                           CORS, security headers, rate limiting,
│   │   │                           trace-ID middleware, exception handlers,
│   │   │                           health router, `/metrics`, versioned API
│   │   │                           router.
│   │   ├── core/
│   │   │   ├── config.py        ← `Settings` (pydantic-settings), one
│   │   │   │                       `@lru_cache`d `get_settings()` singleton.
│   │   │   │                       All env vars are declared here with
│   │   │   │                       defaults — see "Environment Variables".
│   │   │   ├── security.py      ← Argon2id password hashing, JWT
│   │   │   │                       encode/decode helpers.
│   │   │   ├── storage.py       ← Supabase Storage client wrapper (async
│   │   │   │                       `supabase-py`). Lazy singleton client.
│   │   │   │                       `put_bytes`/`get_bytes`/`ensure_bucket`/
│   │   │   │                       `get_client`. Raises
│   │   │   │                       `StorageObjectNotFoundError` on missing
│   │   │   │                       keys. This REPLACED a MinIO
│   │   │   │                       implementation; interface unchanged so
│   │   │   │                       callers didn't need to change.
│   │   │   ├── rate_limit.py    ← slowapi `Limiter`, in-process memory
│   │   │   │                       storage (no Redis). Docstring still
│   │   │   │                       correctly describes this as adequate for
│   │   │   │                       a single-instance/serverless deployment.
│   │   │   ├── logging.py       ← structlog configuration (JSON in prod,
│   │   │   │                       console in dev).
│   │   │   ├── errors.py        ← RFC 9457 `problem+json` exception
│   │   │   │                       handlers.
│   │   │   └── middleware.py    ← `SecurityHeadersMiddleware` (X-Frame-
│   │   │                           Options, X-Content-Type-Options, etc.).
│   │   ├── db/
│   │   │   ├── session.py       ← lazy async engine (`get_engine()`) +
│   │   │   │                       sessionmaker (`get_sessionmaker()`) +
│   │   │   │                       `get_session()` (unused, dead code, see
│   │   │   │                       "Known Issues"). As of the latest
│   │   │   │                       uncommitted fix, `get_engine()` uses
│   │   │   │                       `NullPool` + `connect_args=
│   │   │   │                       {"statement_cache_size": 0}` — required
│   │   │   │                       for compatibility with Supabase's
│   │   │   │                       pgbouncer transaction pooler (see
│   │   │   │                       "Important Decisions").
│   │   │   ├── base.py          ← SQLAlchemy `Base` declarative class.
│   │   │   └── types.py         ← `EmbeddingVector`: a dialect-aware
│   │   │                           `TypeDecorator` — resolves to
│   │   │                           `pgvector.sqlalchemy.Vector(dim)` on
│   │   │                           Postgres, plain `JSON` (list[float]) on
│   │   │                           any other dialect (only SQLite, used by
│   │   │                           hermetic tests via
│   │   │                           `Base.metadata.create_all`).
│   │   ├── models/               ← 18 SQLAlchemy ORM model files — one per
│   │   │                            table, see "Database" section for the
│   │   │                            full list and schema.
│   │   ├── repositories/         ← one per aggregate; org-scoped data
│   │   │                            access. `OrgScopedRepository` base
│   │   │                            class enforces "never leak another
│   │   │                            organization's rows" at the query
│   │   │                            layer.
│   │   ├── services/
│   │   │   ├── auth_service.py       ← register/login/refresh/logout,
│   │   │   │                            refresh-token rotation + reuse/
│   │   │   │                            theft detection.
│   │   │   ├── resume_service.py     ← THE most important file for the ML
│   │   │   │                            pipeline. `upload_and_process()`
│   │   │   │                            does upload → hash-dedup check →
│   │   │   │                            storage write → DB checkpoint
│   │   │   │                            commit → text extraction → OCR
│   │   │   │                            fallback → structured extraction →
│   │   │   │                            skill matching → embedding →
│   │   │   │                            persistence, all synchronously.
│   │   │   │                            This function used to be split
│   │   │   │                            between the API-triggered "upload"
│   │   │   │                            step and a separate arq worker
│   │   │   │                            task — the pivot merged them.
│   │   │   ├── job_service.py        ← create + embed a job description
│   │   │   │                            (always synchronous, even
│   │   │   │                            pre-pivot — cheap single-text
│   │   │   │                            embedding).
│   │   │   ├── search_service.py     ← semantic search orchestration.
│   │   │   └── match_service.py      ← AI matching orchestration (scores +
│   │   │                                 LLM explanation).
│   │   ├── ml/
│   │   │   ├── parser/
│   │   │   │   ├── base.py           ← shared types/exceptions.
│   │   │   │   ├── extract.py        ← `extract_text()`: PyMuPDF for PDF
│   │   │   │   │                        (per-page, OCR fallback if a
│   │   │   │   │                        page's text layer is sparse),
│   │   │   │   │                        python-docx for DOCX, UTF-8 decode
│   │   │   │   │                        for TXT, direct `pytesseract` OCR
│   │   │   │   │                        for standalone images.
│   │   │   │   └── structured.py     ← `extract_structured()`: regex
│   │   │   │                            (email/phone/years-of-experience),
│   │   │   │                            heuristic name guess,
│   │   │   │                            `SkillDictionary.match()` (48-entry
│   │   │   │                            dictionary, longest-alias-first,
│   │   │   │                            word-boundary regex, evidence
│   │   │   │                            snippets), confidence scoring.
│   │   │   │                            `guess_years_experience()` is
│   │   │   │                            exported/public and reused verbatim
│   │   │   │                            for job descriptions in M4 — no
│   │   │   │                            separate JD-parsing pipeline
│   │   │   │                            exists.
│   │   │   ├── embedder/
│   │   │   │   ├── base.py           ← `Embedder` Protocol,
│   │   │   │   │                        `cosine_similarity()` util (used
│   │   │   │   │                        both for the non-Postgres test
│   │   │   │   │                        fallback search path and for M4
│   │   │   │   │                        match scoring).
│   │   │   │   ├── sentence_transformer.py  ← real embedder. Lazy model
│   │   │   │   │                        loading/caching, encoding offloaded
│   │   │   │   │                        via `asyncio.to_thread`. The
│   │   │   │   │                        `sentence-transformers` import
│   │   │   │   │                        itself is deferred into the loader
│   │   │   │   │                        function so importing this module
│   │   │   │   │                        never forces the heavy torch
│   │   │   │   │                        dependency onto a process that only
│   │   │   │   │                        uses the Fake embedder (e.g. tests).
│   │   │   │   ├── fake.py           ← `FakeEmbedder`: deterministic,
│   │   │   │   │                        offline, hashing-trick
│   │   │   │   │                        bag-of-words (not pure random
│   │   │   │   │                        hashing) so cosine similarity still
│   │   │   │   │                        meaningfully tracks vocabulary
│   │   │   │   │                        overlap. Used by all tests.
│   │   │   │   └── __init__.py       ← `get_embedder()` lazy singleton,
│   │   │   │                            selects implementation via
│   │   │   │                            `EMBEDDING_PROVIDER` setting.
│   │   │   │                            `reset_embedder()` for test
│   │   │   │                            isolation.
│   │   │   ├── generation/
│   │   │   │   ├── base.py           ← `GenerationProvider` Protocol,
│   │   │   │   │                        `GenerationRequest`/
│   │   │   │   │                        `GenerationResult`/`Message`
│   │   │   │   │                        dataclasses.
│   │   │   │   ├── engine.py         ← `GenerationEngine` facade,
│   │   │   │   │                        `build_engine()`/
│   │   │   │   │                        `get_generation_engine()` lazy
│   │   │   │   │                        singleton.
│   │   │   │   └── providers/
│   │   │   │       ├── mock.py       ← zero-config default, deterministic
│   │   │   │       │                    echo, no external calls.
│   │   │   │       └── claude.py     ← real `anthropic` SDK
│   │   │   │                            (`AsyncAnthropic`) integration.
│   │   │   │                            Extracts system messages into
│   │   │   │                            Anthropic's top-level `system`
│   │   │   │                            param. Includes a rough per-model
│   │   │   │                            $/token cost estimator (best
│   │   │   │                            effort, not billing-grade).
│   │   │   └── {registry,rag,eval,features,explain}/  ← EMPTY placeholder
│   │   │                            packages with explanatory docstrings.
│   │   │                            Deliberately never implemented (see
│   │   │                            "Project Goal" §4). Do not be surprised
│   │   │                            by these being empty — that is
│   │   │                            intentional, not incomplete work.
│   │   ├── api/
│   │   │   ├── deps.py           ← `get_db` (session dependency),
│   │   │   │                        `get_current_user` (JWT decode + user
│   │   │   │                        load with eager-loaded
│   │   │   │                        roles→permissions),
│   │   │   │                        `require_permissions(*codes)`
│   │   │   │                        dependency factory, `get_generation_engine`.
│   │   │   ├── health.py         ← `/health` (liveness, no checks) and
│   │   │   │                        `/ready` (readiness, checks DB
│   │   │   │                        connectivity only — no Redis check
│   │   │   │                        anymore).
│   │   │   └── v1/
│   │   │       ├── router.py     ← aggregates all sub-routers under
│   │   │       │                    `/api/v1`.
│   │   │       ├── routers/      ← auth, resumes, candidates, jobs,
│   │   │       │                    search, match — one file each.
│   │   │       └── schemas/      ← envelope, auth, resume, job, search,
│   │   │                            match — Pydantic request/response
│   │   │                            models.
│   │   └── observability/
│   │       ├── trace.py          ← `TraceIDMiddleware`: honors an inbound
│   │       │                        trace-ID header, stamps it on every log
│   │       │                        line and response.
│   │       └── metrics.py        ← Prometheus `/metrics` endpoint.
│   └── tests/
│       ├── conftest.py           ← REWRITTEN in the pivot: in-memory
│       │                            SQLite (`StaticPool`, single shared
│       │                            connection) via `Base.metadata
│       │                            .create_all` (NOT via Alembic).
│       │                            `FakeStorage` (in-memory dict)
│       │                            monkeypatched over
│       │                            `app.core.storage.{put_bytes,
│       │                            get_bytes}`. `FakeEmbedder`
│       │                            monkeypatched over `get_embedder` at
│       │                            both import sites that resolve it
│       │                            directly:
│       │                            `app.services.resume_service` and
│       │                            `app.services.job_service`. RBAC (10
│       │                            permissions, 2 roles) and 7 test
│       │                            skills seeded per-test. Rate limiter
│       │                            globally disabled. Tests override the
│       │                            `get_db` FastAPI dependency directly —
│       │                            `app/db/session.py::get_engine()` is
│       │                            NEVER called by the test suite (it is
│       │                            exclusively the production/asyncpg
│       │                            code path). No queue/arq patching
│       │                            (removed in the pivot — there's no
│       │                            queue anymore).
│       ├── unit/                 ← security, parser (extract+structured),
│       │                            embedder, db_types.
│       └── integration/          ← auth, readiness, resumes, search, match.
└── frontend/
    ├── next.config.ts            ← minimal; the Docker-era
    │                                `output: "standalone"` setting was
    │                                removed in the pivot (irrelevant/
    │                                counterproductive on Vercel).
    ├── .env.example
    ├── package-lock.json         ← the REAL frontend lockfile (distinct
    │                                from the stray root-level one).
    └── src/
        ├── app/
        │   ├── page.tsx                          ← landing page, shows
        │   │                                         live backend health.
        │   ├── (auth)/login/page.tsx              ← login form.
        │   └── (dashboard)/{layout,dashboard/page}.tsx  ← protected shell,
        │                                              shows logged-in
        │                                              user's roles/
        │                                              permissions.
        ├── lib/
        │   ├── api/client.ts      ← thin typed fetch wrapper. Access token
        │   │                         held in memory (module-level
        │   │                         variable, never localStorage).
        │   │                         Refresh token cookie sent via
        │   │                         `credentials: "include"`. A 401
        │   │                         triggers exactly one transparent
        │   │                         refresh-and-retry. Unwraps the
        │   │                         `{data, meta}` envelope. Implements
        │   │                         ONLY register/login/logout/
        │   │                         restoreSession/getCurrentUser/
        │   │                         getHealth — **no resume/job/search/
        │   │                         match calls exist client-side yet.**
        │   ├── auth/context.tsx   ← React auth context; does silent
        │   │                         session restore via the refresh
        │   │                         cookie on mount.
        │   └── utils.ts
        └── components/{providers.tsx, ui/, features/}
```

---

# Technology Stack

### Frontend
- **Next.js** 15.1.6 (App Router)
- **React** 19.0.0 / react-dom 19.0.0
- **TypeScript**
- **TailwindCSS** 3.4.17 (shadcn/ui conventions, though shadcn's CLI/
  component generator itself was not run — conventions only)
- `clsx` + `tailwind-merge` for conditional class composition
- ESLint 9.18.0 + `eslint-config-next`

### Backend
- **FastAPI** (Python 3.12)
- **Uvicorn** (`[standard]` extras) — local dev ASGI server
- **Pydantic v2** (`pydantic[email]`) + **pydantic-settings** for typed env config
- **structlog** — structured JSON logging
- **prometheus-client** — `/metrics` endpoint
- **slowapi** — rate limiting (in-process memory storage, no Redis)
- **argon2-cffi** — Argon2id password hashing
- **pyjwt** — JWT encode/decode
- **python-multipart** — multipart/form-data (file upload) parsing

### Database
- **Supabase-hosted PostgreSQL** with the **pgvector** extension
- **SQLAlchemy 2.0** (async, `sqlalchemy[asyncio]`)
- **asyncpg** — async Postgres driver
- **Alembic** — migrations (4 revisions, source of truth for schema; no
  hand-maintained SQL files)
- **pgvector** (Python package) — `pgvector.sqlalchemy.Vector` SQLAlchemy
  type + comparator, used natively (not a Python-side approximation) on the
  Postgres dialect

### Storage
- **Supabase Storage**, accessed via the official **`supabase-py`** async
  client (`AsyncClient` via `acreate_client`)

### Embeddings
- **sentence-transformers**, default model **`all-MiniLM-L6-v2`** (384
  dimensions, L2-normalized)
- A deterministic offline **`FakeEmbedder`** (hashing-trick bag-of-words)
  used exclusively by the test suite

### LLM
- **Anthropic Claude** via the **`anthropic`** SDK (`AsyncAnthropic`),
  behind a provider-agnostic **Generation Engine** abstraction
- **Mock** provider (deterministic echo) as the zero-config default

### Parsing / OCR
- **PyMuPDF** (`fitz`) — PDF text extraction + page rasterization
- **python-docx** — DOCX text extraction
- **pytesseract** — OCR, wraps the **system `tesseract-ocr` binary** (a
  real external dependency — see "Deployment"/"Known Issues", this is the
  single biggest deployment risk in the project)
- **Pillow** — image handling for OCR

### ORM
- **SQLAlchemy 2.0**, fully async, declarative models under `app/models/`

### Deployment (current plan — see "Deployment" section for full rationale)
- **Frontend:** Vercel (Next.js, zero-config)
- **Backend:** Vercel Python serverless runtime (`@vercel/python`) —
  **a user-accepted risk, not a confidently-recommended choice** (see below)
- **Database + Storage:** Supabase (external managed service)
- No Docker, no Redis, no message queue, no background workers anywhere

### Testing
- **pytest** + **pytest-asyncio** (`asyncio_mode = "auto"`)
- **httpx** — FastAPI `TestClient`/async client
- **aiosqlite** — in-memory async SQLite for hermetic tests
- **ruff** — linting + formatting (`ruff check .` / `ruff format --check .`)
- **mypy** (`strict = true`) — static type checking

---

# Current Architecture

```mermaid
flowchart TB
    subgraph Browser
        U[User]
    end

    subgraph Vercel_FE["Vercel — Frontend Project"]
        FE["Next.js App Router\n(landing / login / dashboard only)"]
    end

    subgraph Vercel_BE["Vercel — Backend Project (Python runtime)"]
        API["FastAPI ASGI app\n(single serverless function,\nrouted via backend/api/index.py)"]
    end

    subgraph Supabase["Supabase (external managed service)"]
        PG[("Postgres + pgvector\nHNSW indexes")]
        ST[("Supabase Storage\n'resumes' bucket, private")]
    end

    U -->|HTTPS| FE
    FE -->|"fetch(), credentials: include\nJSON over HTTPS"| API
    API -->|asyncpg, transaction pooler\nport 6543| PG
    API -->|supabase-py async client\nservice role key| ST
```

### Resume ingestion / parsing flow

```mermaid
sequenceDiagram
    participant C as Client
    participant API as FastAPI (resumes router)
    participant Svc as ResumeService
    participant Store as Supabase Storage
    participant DB as Postgres
    participant Parse as ml/parser
    participant Emb as ml/embedder

    C->>API: POST /api/v1/resumes (multipart file)
    API->>Svc: upload_and_process(file, org, user)
    Svc->>Svc: validate extension + size
    Svc->>Svc: SHA-256 hash bytes
    Svc->>DB: check for existing resume with same hash
    alt already parsed (idempotent re-upload)
        Svc-->>API: return existing resume unchanged
    else new or previously failed
        Svc->>Store: put_bytes(key, raw bytes)
        Svc->>DB: create/update resumes row, status=parsing
        Svc->>DB: COMMIT (checkpoint — survives a later rollback)
        Svc->>Parse: extract_text() [PyMuPDF / OCR / docx / txt]
        Parse-->>Svc: raw_text
        Svc->>Parse: extract_structured(raw_text) [regex + SkillDictionary]
        Parse-->>Svc: structured fields + matched skills + confidence
        Svc->>DB: create/update candidates + candidate_skills, FLUSH
        Svc->>Emb: embed(["full","summary","skills"] chunks)
        Emb-->>Svc: 384-dim vectors (SentenceTransformer, offloaded via asyncio.to_thread)
        Svc->>DB: replace resume_embeddings rows for this candidate
        Svc->>DB: resume.status=parsed, COMMIT
    end
    Svc-->>API: ResumeResponse
    API-->>C: 200 {resume, candidate_id}
    Note over Svc,DB: On any exception in the parse phase,\nrollback only the parse-phase writes,\nresume.status=failed + error_message, COMMIT.\n(The "parsing" checkpoint commit prevents\nthe failure's rollback from also undoing\nthe resume row's own insert — a real bug\nfixed during the pivot.)
```

### Semantic search & AI matching flow

```mermaid
flowchart LR
    JobCreate["POST /api/v1/jobs\n{title, raw_text}"] --> EmbedJob["embed raw_text\n(single 'full' chunk)"]
    EmbedJob --> JobDB[("jobs + job_embeddings")]

    Search["POST /api/v1/search\n{job_id, limit}"] --> LookupVec["load job's 'full' vector"]
    LookupVec --> PGQ{"dialect?"}
    PGQ -->|Postgres| Native["native pgvector query:\nORDER BY embedding <=> :vector\nLIMIT :limit\n(HNSW-backed, return_type=Float)"]
    PGQ -->|SQLite tests only| Fallback["Python brute-force\ncosine_similarity() ranking"]
    Native --> Ranked["ranked candidate_id + score list\n(org-scoped)"]
    Fallback --> Ranked

    Match["POST /api/v1/match\n{job_id, candidate_id}"] --> Facts["compute:\nsemantic_score (cosine)\nskill_score (SkillDictionary overlap)\nexperience_score (years comparison)"]
    Facts --> Overall["overall = 0.5*semantic + 0.3*skill + 0.2*experience"]
    Overall --> LLM["GenerationEngine.generate()\nprompt grounded ONLY in the\nfacts above — LLM narrates,\nnever invents"]
    LLM --> Upsert[("match_results\nupsert on (job_id, candidate_id)")]
```

---

# Database

All tables use a UUID primary key (`id`, `uuid.uuid4` Python-side default)
unless noted. Most have `created_at`/`updated_at` (`TimestampMixin`);
embedding tables and `candidate_skills` have only `created_at` (or none,
for the pure association tables).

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

**18 tables total.**

## Vector columns

- `job_embeddings.embedding` and `resume_embeddings.embedding` are
  `vector(384)` on Postgres (native `pgvector.sqlalchemy.Vector` type via the
  dialect-aware `EmbeddingVector` `TypeDecorator` in `app/db/types.py`), or
  plain `JSON` (list[float]) on any other SQLAlchemy dialect (SQLite only,
  used exclusively by hermetic tests via `Base.metadata.create_all` — the
  Alembic migrations never target SQLite).
- HNSW indexes on both embedding columns:
  `postgresql_using="hnsw"`, `postgresql_ops={"embedding": "vector_cosine_ops"}`.
- Similarity search issues a native `ORDER BY embedding <=> :query LIMIT k`
  query via `Column.op("<=>", return_type=Float)(query_vector)` — the
  explicit `return_type=Float` is REQUIRED (see "Known Issues" — a real bug
  was found and fixed here).

## Migrations (apply in this exact order — `alembic upgrade head` runs all)

1. **`304ea7613462_identity_and_auth.py`** — creates organizations,
   permissions, roles, role_permissions, users, audit_logs, preferences,
   profiles, refresh_tokens, user_roles. Seeds **10 permissions**
   (`candidates:read`, `candidates:write`, `jobs:read`, `jobs:write`,
   `reports:read`, `reports:generate`, `search:execute`, `users:read`,
   `users:manage`, `org:manage`) and **2 roles** (`admin` = all 10,
   `recruiter` = all except `users:manage`/`org:manage`).
2. **`d59c71842e29_resumes_candidates_skills.py`** — creates skills,
   resumes, candidates, candidate_skills. Seeds **48 skills** across
   categories (language, framework, ml, database, devops, tools,
   architecture, methodology, soft-skill).
3. **`7a3f9c21b6de_semantic_search_embeddings.py`** — creates jobs,
   job_embeddings, resume_embeddings with **native pgvector `vector(384)`
   columns** and **HNSW indexes**. Defensively runs `CREATE EXTENSION IF NOT
   EXISTS vector`. **This migration is Postgres-only** — it imports
   `pgvector.sqlalchemy.Vector` directly and will fail against SQLite (by
   design; migrations never target SQLite).
4. **`9d4e2a7f1c83_match_results.py`** — creates match_results.

All 4 migrations have been verified to `upgrade`/`downgrade` cleanly against
a real Postgres+pgvector instance (a local Docker container standing in for
Supabase). **Never yet applied against a real Supabase project.**

Two bugs were found and fixed in these migrations (see "Important
Decisions"/"Known Issues" for full detail): a timezone-naive
`sa.column()`/`sa.table()` bulk-insert helper mismatch in migrations 1 and 2
(fixed, already committed), and — separately, in application code, not a
migration — the pgvector `return_type=Float` fix.

---

# API

Base path for all versioned endpoints: `/api/v1`. Unversioned:
`/health`, `/ready`, `/metrics`.

All successful responses are wrapped in an envelope:
`{"data": <payload>, "meta": {"trace_id": "..."}}`. Errors are RFC 9457
`problem+json`: `{"type", "title", "status", "detail", "code", "instance"}`.

### Auth (`/api/v1/auth`)

| Method | Path | Request | Response | Purpose |
|---|---|---|---|---|
| POST | `/register` | `{email, password, full_name, organization_name}` | `201` `{user, token}` + sets refresh cookie | Create a new org + its first admin user |
| POST | `/login` | `{email, password}` | `200` `{user, token}` + sets refresh cookie | Authenticate |
| POST | `/refresh` | (refresh cookie only) | `200` `{user, token}` + rotates cookie | Rotate access token |
| POST | `/logout` | (refresh cookie only) | `200` `{detail}` + clears cookie | Revoke the refresh token family |
| GET | `/me` | Bearer access token | `200` `UserResponse` | Current user info |

`UserResponse`: `{id, email, org_id, full_name, roles[], permissions[]}`.
`TokenResponse`: `{access_token, token_type: "bearer", expires_in}`.

Registration always creates a brand-new organization — there is no "join an
existing org" invite flow. The first user of a new org is auto-assigned the
`admin` role.

### Resumes (`/api/v1/resumes`) — requires `candidates:write` (upload) / `candidates:read` (get)

| Method | Path | Request | Response | Purpose |
|---|---|---|---|---|
| POST | `` | multipart `file` upload | **`200`** `ResumeResponse` (status is `parsed` or `failed` — fully synchronous) | Upload + parse + embed a resume in one request |
| GET | `/{resume_id}` | — | `200` `ResumeResponse`, or `404` | Check resume status |

`ResumeResponse`: `{id, status, original_filename, mime_type, error_message,
candidate_id (nullable), created_at, updated_at}`.

Note: the status code changed from `202 Accepted` (old async design, before
the pivot) to `200 OK` (current synchronous design).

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
| POST | `` | `{job_id, limit? (default 10, max 100)}` | `200` `{job_id, results: [{candidate_id, full_name, current_title, email, score}]}` | Semantic search: rank org's candidates against a job |

Returns `404` if the job doesn't exist or belongs to another org (org
isolation strictly enforced — no cross-tenant leakage).

### Match (`/api/v1/match`) — requires `reports:generate`

| Method | Path | Request | Response | Purpose |
|---|---|---|---|---|
| POST | `` | `{job_id, candidate_id}` | `200` `MatchResponse` | Compute/update AI match score + explanation |

`MatchResponse`: `{job_id, candidate_id, overall_score, semantic_score,
skill_score, experience_score, matched_skills[], missing_skills[],
candidate_years, required_years, explanation, explanation_model}`.

Re-matching the same job+candidate pair updates the existing row (unique
constraint on `(job_id, candidate_id)`), it does not duplicate.

### Ops (unversioned)

| Method | Path | Response | Purpose |
|---|---|---|---|
| GET | `/health` | `{status, service, version, environment, trace_id}` | Liveness — no external checks |
| GET | `/ready` | `{status, checks: {database}}`, `503` if unhealthy | Readiness — checks DB connectivity only |
| GET | `/metrics` | Prometheus text format | Metrics scrape target |

**Frontend note:** the frontend API client (`frontend/src/lib/api/client.ts`)
currently implements only the auth endpoints + `getHealth()`. There is
**no client-side code calling the resumes/candidates/jobs/search/match
endpoints** — those are exercised only via direct HTTP (curl, tests). If
asked to build frontend UI for these features, this file is where new
client functions should be added, following the existing `request<T>()`
wrapper pattern (envelope-unwrapping, 401-triggers-refresh-retry logic).

---

# Machine Learning Pipeline

### 1. Resume upload (`POST /api/v1/resumes`, multipart file)
Validates file extension (`.pdf`/`.docx`/`.txt`/`.png`/`.jpg`/`.jpeg`) and
size (≤`MAX_UPLOAD_SIZE_MB`, default 10MB). SHA-256-hashes the raw bytes;
if a resume with the same hash already exists in this org with
`status=parsed`, returns it unchanged (idempotent re-upload). A previously
`failed` upload with the same hash is retried.

### 2. Object storage
Raw bytes are uploaded to **Supabase Storage** at key
`resumes/{org_id}/{resume_id}{ext}`, via `app/core/storage.py`. The `resumes`
row is created/updated with `status=parsing` and **committed** (this commit
is a checkpoint — see "Important Decisions" for why).

### 3. Text extraction (`app/ml/parser/extract.py::extract_text`)
- **PDF**: PyMuPDF (`fitz`) `page.get_text()` per page. If a page's
  extracted text is sparse (fewer than `OCR_MIN_CHARS_PER_PAGE`, default 20,
  characters), that page is rasterized (`page.get_pixmap(dpi=200)`) and
  OCR'd via pytesseract.
- **DOCX**: `python-docx` paragraph text.
- **TXT**: UTF-8 decode.
- **PNG/JPG/JPEG**: OCR'd directly via pytesseract (no text-layer check —
  images have none).

### 4. OCR fallback
`pytesseract` wraps the **system `tesseract-ocr` binary** — this is a real
external dependency, not a pure-Python library. It must be installed
separately on whatever host runs the backend. **This is the single biggest
deployment risk in the project** — see "Deployment" and "Known Issues".

### 5. Structured/skill extraction (`app/ml/parser/structured.py::extract_structured`)
- Regex extraction: email, phone, years-of-experience ("N years" pattern).
- Heuristic: first short alpha-only line of the text = candidate name guess.
- `SkillDictionary.match(text)`: longest-alias-first, word-boundary regex
  matching against the 48-entry seeded skills dictionary, producing
  evidence snippets per match.
- Confidence score: base 0.3, +0.2 if email found, +0.15 if name found,
  +0.2/+0.1 for skill-count signals, +0.05 if years found, −0.15 if OCR was
  used anywhere in extraction; clamped to [0, 1].
- This exact same `SkillDictionary.match()` and a public
  `guess_years_experience()` function are **reused verbatim** for job
  descriptions in the matching flow (M4) — there is no separate JD-parsing
  pipeline.

### 6. Candidate + skill persistence
Creates/updates the `candidates` row and `candidate_skills` rows (matched
skills only, `source="extracted"`). Flushed (not yet committed) to obtain
`candidate.id` for foreign keys used by the embedding step.

### 7. Embedding generation (`app/ml/embedder/` via `get_embedder()`)
Three chunks are embedded per candidate (all from the same
`SentenceTransformerEmbedder`, `all-MiniLM-L6-v2`, 384-dim, L2-normalized,
encoding offloaded to a thread via `asyncio.to_thread`):
- `"full"` — the entire extracted text
- `"summary"` — the first 3 lines of the text (if present)
- `"skills"` — a comma-joined string of matched skill canonical names (if
  any matched)

All existing `resume_embeddings` rows for this candidate are replaced
(delete + insert) on every (re-)parse.

### 8. Persistence + final commit
`resume.status = "parsed"`, `raw_text` saved, an audit log entry written,
then **COMMIT**. If any exception occurred anywhere from step 3 through 7,
only the parse-phase writes are rolled back; `resume.status = "failed"` with
a truncated error message is set and committed separately (the resume row
itself, committed at the step-2 checkpoint, survives).

### 9. Job description embedding (`POST /api/v1/jobs`)
Simpler, always-synchronous flow (this one was synchronous even
pre-pivot): create the `Job` row → embed `raw_text` as a single `"full"`
chunk → persist `Job` + `JobEmbedding` → commit → return `201`. No OCR, no
structured extraction for jobs — skills/years are derived on the fly at
search/match time by reusing the resume parser's `SkillDictionary`/
`guess_years_experience()` against the job's `raw_text`.

### 10. Vector search (`POST /api/v1/search`)
Looks up the job's `"full"` embedding vector, then calls
`ResumeEmbeddingRepository.search_similar(org_id, vector,
chunk_type="full", limit)`:
- **On Postgres**: `SELECT candidate_id, embedding <=> :vector AS distance
  FROM resume_embeddings JOIN candidates ... WHERE org_id=... AND
  chunk_type='full' ORDER BY distance LIMIT :limit` — native pgvector,
  HNSW-index-backed, `score = 1 - distance`.
- **On any other dialect** (tests only, SQLite): fetches all matching rows
  and computes `cosine_similarity()` in pure Python, sorts, slices.
Results are hydrated into `Candidate` rows (org-scoped — no cross-tenant
leakage) and returned ranked.

### 11. AI resume matching (`POST /api/v1/match`)
Loads the `Job` (with embeddings) and `Candidate` (with embeddings +
skills), both org-scoped. Then:
- `semantic_score = max(0, cosine_similarity(job_full_vec, candidate_full_vec))`
- `job_skills = SkillDictionary.match(job.raw_text)` (reused parser code)
- `candidate_skills = {cs.skill.canonical_name for cs in candidate.skills}`
- `matched = job_skills ∩ candidate_skills`; `missing = job_skills − candidate_skills`
- `skill_score = len(matched) / len(job_skills)` (1.0 if the job text has no
  recognized skills at all)
- `required_years = guess_years_experience(job.raw_text)` (reused parser regex)
- `experience_score`: 1.0 if no requirement is stated in the job text; 0.5
  if a requirement is stated but the candidate's years are unknown; else
  `clamp(candidate_years / required_years, 0, 1)`
- `overall = clamp(0.5·semantic + 0.3·skill + 0.2·experience, 0, 1)`
  (weights configurable via `MATCH_SEMANTIC_WEIGHT`/`MATCH_SKILL_WEIGHT`/
  `MATCH_EXPERIENCE_WEIGHT`)

### 12. LLM-generated match explanation
The prompt instructs the model to act as a recruiting assistant and narrate
**using ONLY the facts already computed above** (overall score, semantic
score, matched/missing skills, candidate/required years — all injected as
plain text into the prompt) — it is explicitly told not to invent skills,
scores, or experience. Sent via `GenerationEngine.generate(...)`. The `mock`
provider deterministically echoes; the `claude` provider (if
`GENERATION_PROVIDER=claude` + `ANTHROPIC_API_KEY` are set) produces real
prose from Claude. **Any exception during generation is caught and a
templated fallback string is used instead** — an LLM failure never fails
the whole match request.

### 13. Upsert
`MatchResult` is upserted keyed on `(job_id, candidate_id)` — re-matching
the same pair updates the existing row rather than creating a duplicate.

### Full list of models/libraries used in the ML pipeline
- `sentence-transformers` — `all-MiniLM-L6-v2` (384-dim) for all embeddings
- `pymupdf` (`fitz`) — PDF text extraction + page rasterization for OCR
- `pytesseract` + system `tesseract-ocr` binary — OCR
- `python-docx` — DOCX text extraction
- `Pillow` — image handling for OCR
- `pgvector` (Python package, `pgvector.sqlalchemy.Vector`) — native
  Postgres vector column type + comparator
- `anthropic` — Claude SDK (real LLM, optional, behind `GENERATION_PROVIDER=claude`)
- Plain `re` (regex) — email/phone/years-of-experience extraction; **no NER
  library is used anywhere** in this project

---

# Deployment

## Current deployment plan
- **Frontend** → Vercel (a Vercel project with Root Directory = `frontend`,
  zero-config Next.js detection).
- **Backend** → Vercel (a *separate* Vercel project with Root Directory =
  `backend`, Python runtime via `@vercel/python`, detected via
  `backend/vercel.json` + `backend/requirements.txt`).
- **Database** → a real Supabase project's Postgres instance (with the
  `pgvector` extension enabled), schema applied via `alembic upgrade head`.
- **Storage** → the same Supabase project's Storage, a private bucket
  (default name `resumes`, configurable via `SUPABASE_STORAGE_BUCKET`).

**Nothing has been deployed live yet.** All verification to date has been
against a local Docker Postgres container standing in for Supabase, and
against the hermetic pytest suite (SQLite + fakes). No real Supabase project
or Vercel project has been exercised in this environment.

## Why Docker was removed
Docker Compose (Postgres+pgvector, Redis, MinIO containers) existed purely
to support local development and self-hosted deployment of a
horizontally-scalable service. Once the project's purpose was redefined as
a portfolio piece that needs to be "trivially deployable" for a reviewer to
see live, Docker added setup friction (a reviewer would need Docker
installed, would need to run `docker compose up`, etc.) with no benefit to
the ML story being told. It was removed entirely, along with both
`Dockerfile`s, both `.dockerignore`s, and the `docker/` directory (including
`docker/postgres/init.sql`).

## Why Redis, ARQ, and MinIO were removed
- **Redis + ARQ** existed solely to support asynchronous background
  processing of resume uploads (a queue + worker process). Once the resume
  pipeline was made synchronous (see below), there was nothing left for
  them to do. Removing them also removes an entire category of "is the
  worker process still running / did the job get picked up" operational
  concerns that a portfolio reviewer should never have to think about.
- **MinIO** was the self-hosted S3-compatible object storage used in the
  Docker-based design. It required its own container to run and manage.
  Since the project moved to Supabase for the database anyway, using
  Supabase's own Storage product for files as well means **one managed
  service** instead of "a managed Postgres + a self-hosted MinIO container,"
  which is strictly simpler to deploy and explain.

## Why Supabase replaced MinIO (specifically)
Supabase was already the chosen destination for Postgres (for its
first-class `pgvector` support and generous free tier), so using its
Storage product too collapses "database" and "file storage" into a single
external dependency with a single set of credentials, rather than two
independent services to provision and monitor. The `core/storage.py`
interface (`put_bytes`/`get_bytes`/`StorageObjectNotFoundError`) was
preserved exactly, so no caller code (`ResumeService`) needed to change —
only the implementation underneath swapped from a MinIO SDK client to the
official async `supabase-py` client, using the **service role key** (bypasses
Row Level Security — trusted server-side code, must never be exposed to the
browser).

## Why synchronous processing was chosen (over keeping async workers)
Once Redis/ARQ were removed, resume processing had to either (a) become
synchronous, or (b) find some other async mechanism (e.g. Vercel's own
background functions, or a different queue product). Synchronous was
chosen because: it requires zero additional infrastructure, it makes the
API trivially easy to demo (`curl` a file, get a fully-processed resume
back in one response, no polling), and the actual processing time for one
resume (parse + OCR-if-needed + embed one short document) is small enough
to fit comfortably within a single HTTP request/response cycle for a
portfolio-scale demo (not validated at any real production scale — that
tradeoff is explicit and accepted).

**A real bug was found and fixed while making this change**: the resume row
was originally only `flush()`ed (not `commit()`ed) before the risky
parse/embed logic began. If parsing then failed and the code called
`session.rollback()`, that rollback would undo the **resume row's own
INSERT** (since it was never durably committed), leaving the ORM's identity
map out of sync with the database — the subsequent `_mark_failed()` UPDATE
would silently affect zero rows, losing the failure record entirely. Fixed
by committing the `status=parsing` checkpoint **before** attempting the
parse/embed logic, exactly mirroring what the original background-worker
task did in its own separate transaction.

## Why Vercel backend "may be problematic" — full audit findings

A pre-deployment audit was performed (inspecting the actual dependency
tree, the OCR mechanism, and Vercel's Python runtime constraints) and found
**three concrete, evidence-based problems**:

1. **OCR is a hard functional blocker.** `pytesseract` does not bundle the
   `tesseract-ocr` binary — it shells out to a system binary that must
   already be installed on the host. Vercel's `@vercel/python` builder only
   installs Python packages from `requirements.txt`; it has **no mechanism
   to install system/OS packages**, and no Dockerfile support for the
   Python runtime (unlike Render or Fly.io, which do allow custom Docker
   images). This was confirmed by recovering the project's own
   pre-pivot `Dockerfile` from git history, which had an explicit
   `apt-get install tesseract-ocr` step — that step simply cannot happen on
   Vercel. **Consequence: any resume that needs OCR (scanned PDFs with a
   sparse text layer, or direct image uploads) will fail parsing in
   production.** Because of the checkpoint-commit bug fix described above,
   this failure is *graceful* — the resume ends up with `status=failed` and
   an error message, not a crash — but the feature will not work.
   Text-native PDFs, DOCX, and TXT resumes are unaffected.
2. **Function size risk.** `sentence-transformers` pulls in `torch` as a
   transitive dependency. Installing `torch` from the default PyPI index
   (with no explicit CPU-only pin) resolves to a build that bundles the
   full CUDA/NVIDIA runtime stack (multiple gigabytes unpacked) — useless
   on Vercel (no GPU available) and almost certainly over Vercel's
   serverless function size ceiling (`backend/vercel.json` already has to
   set the maximum allowed override, `"maxLambdaSize": "250mb"`). **A
   mitigation has been applied** (see below): `backend/requirements.txt` now
   pins the CPU-only torch build via `--extra-index-url
   https://download.pytorch.org/whl/cpu` + `torch>=2.2,<3`. This
   significantly reduces the bundle size but **does not guarantee** the
   final combined bundle (torch + transformers + pymupdf + pillow + numpy)
   fits under the limit — this remains an open, unverified risk until an
   actual deployment is attempted.
3. **Cold-start execution time risk.** The synchronous pipeline imports
   `torch` and loads the MiniLM model weights (~90MB) on top of doing actual
   OCR/parsing/embedding work, all inside one request. On a cold Vercel
   function invocation, this could plausibly approach or exceed Vercel's
   request duration caps (10s on Hobby, higher — up to 60s or more with
   Fluid Compute — on paid plans), though this has not been measured
   empirically.

## The Render recommendation (offered, explicitly declined by the user)
Given the above, **Render** (a Docker-based Web Service) was recommended as
the simplest alternative backend host: it allows a normal Dockerfile (so
`apt-get install tesseract-ocr` just works), runs as a long-lived container
(no serverless size/cold-start ceiling), and needs no CLI tooling beyond a
GitHub-connected dashboard (unlike Fly.io, which needs the `flyctl` CLI and
manual volume/region configuration for a comparable setup). **The user was
asked to choose between Render (recommended), Fly.io, or staying on
Vercel-only, and explicitly chose to stay on Vercel-only, accepting the
OCR-breaks-in-production and function-size-risk consequences that were
spelled out to them at the time of the decision.** This is a deliberate,
informed, user-owned decision — **do not silently re-litigate it or
"helpfully" migrate the backend to Render/Fly.io without the user explicitly
asking for that again.** If a live deployment attempt fails outright due to
function size (not just OCR), that is the point at which revisiting the
hosting choice becomes appropriate to raise with the user again — but raise
it, don't just do it.

## Deployment steps once a real Supabase/Vercel are available (not yet performed)
1. Create a Supabase project; enable the `pgvector` extension (the migration
   also defensively runs `CREATE EXTENSION IF NOT EXISTS vector`, but it can
   also be enabled manually via the Supabase SQL Editor).
2. Run `alembic upgrade head` from a local machine, pointed at the
   Supabase `DATABASE_URL` (transaction pooler connection string, port
   6543), to provision the full schema (including seeded RBAC + skills).
3. Create a private Storage bucket (`resumes` by default).
4. Create two Vercel projects from the same GitHub repo: backend (Root
   Directory `backend`) and frontend (Root Directory `frontend`).
5. Set all required environment variables on each project (see "Environment
   Variables" below — this includes `COOKIE_SAMESITE=none` and
   `COOKIE_SECURE=true` on the backend, which are **not** the defaults, and
   are required specifically because the two Vercel projects will live on
   different `*.vercel.app` subdomains, which browsers treat as different
   *sites* — see "Important Decisions").
6. Deploy both. Verify `GET /health` and `GET /ready` on the deployed
   backend, then exercise the API via the curl examples in README.md.
7. Watch the backend deployment closely for a function-size failure (the
   CUDA-stack risk above) — if it fails, the fallback path is either
   escalating to a higher size-limit Vercel tier if available, or
   reconsidering Render/Fly.io (raise with the user, per above), or
   swapping the `Embedder` implementation for a hosted embeddings API
   behind the existing `Embedder` interface (`app/ml/embedder/`) — the
   abstraction already supports this kind of provider swap without touching
   callers.

---

# Environment Variables

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `DATABASE_URL` | yes | dev placeholder (local Postgres) | Async Postgres DSN, asyncpg driver. **Production value:** Supabase's Transaction pooler connection string, e.g. `postgresql+asyncpg://postgres.YOUR_PROJECT_REF:YOUR_DB_PASSWORD@aws-0-REGION.pooler.supabase.com:6543/postgres` (port 6543, not 5432). |
| `SUPABASE_URL` | yes | `""` | Supabase project URL, e.g. `https://YOUR_PROJECT_REF.supabase.co`. Used by the storage client. |
| `SUPABASE_ANON_KEY` | yes | `""` | Supabase anon/public key (fallback if the service role key is unset). |
| `SUPABASE_SERVICE_ROLE_KEY` | yes | `""` | Server-side key, **bypasses Row Level Security** — used preferentially for storage ops. Never expose to the browser. |
| `SUPABASE_STORAGE_BUCKET` | no | `"resumes"` | Bucket name for resume uploads. |
| `ENVIRONMENT` | no | `"development"` | `"production"` toggles JSON log output. |
| `LOG_LEVEL` | no | `"INFO"` | structlog level. |
| `MAX_UPLOAD_SIZE_MB` | no | `10` | Resume upload size limit. |
| `OCR_MIN_CHARS_PER_PAGE` | no | `20` | Below this per-page character count, a PDF page triggers OCR fallback. |
| `GENERATION_PROVIDER` | no | `"mock"` | `"mock"` (zero-config, deterministic) or `"claude"` (real LLM). |
| `ANTHROPIC_API_KEY` | only if `claude` | `""` | Anthropic API key. |
| `ANTHROPIC_MODEL` | no | `"claude-sonnet-4-5"` | Claude model name. |
| `EMBEDDING_PROVIDER` | no | `"sentence-transformers"` | `"sentence-transformers"` (real) or `"fake"` (tests only — meaningless in prod, do not use it there). |
| `EMBEDDING_MODEL` | no | `"all-MiniLM-L6-v2"` | HuggingFace model name. |
| `EMBEDDING_DIMENSION` | no | `384` | **MUST match the model's real output dimension** — not auto-detected. Changing `EMBEDDING_MODEL` without also updating this (and writing a new migration, per "never mix vector spaces") will silently produce wrong-shaped vectors or runtime errors. |
| `SEARCH_DEFAULT_LIMIT` | no | `10` | Currently unused by the search endpoint (which has its own inline default) — dead config value. |
| `MATCH_SEMANTIC_WEIGHT` | no | `0.5` | Match score weighting. |
| `MATCH_SKILL_WEIGHT` | no | `0.3` | Match score weighting. |
| `MATCH_EXPERIENCE_WEIGHT` | no | `0.2` | Match score weighting. |
| `CORS_ORIGINS` | yes | `"http://localhost:3000"` | Comma-separated allowed browser origins. **Production value:** the frontend's exact deployed URL, e.g. `https://your-app.vercel.app` (no trailing slash). |
| `JWT_SECRET` | yes (32+ bytes in prod) | insecure dev default | Access-token signing secret. **Must** be overridden with a real random 32+ byte value in production. |
| `JWT_ALGORITHM` | no | `"HS256"` | JWT algorithm. |
| `ACCESS_TOKEN_TTL_MINUTES` | no | `15` | Access token lifetime. |
| `REFRESH_TOKEN_TTL_DAYS` | no | `7` | Refresh token lifetime. |
| `REFRESH_COOKIE_NAME` | no | `"tip_refresh"` | Cookie name. |
| `COOKIE_SECURE` | no | `False` | **Production value: `true`.** Required alongside `COOKIE_SAMESITE=none`. |
| `COOKIE_DOMAIN` | no | `None` | Cookie domain scope; leave unset unless using a custom domain shared by both projects. |
| `COOKIE_SAMESITE` | no | `"strict"` | **Production value (two separate `*.vercel.app` projects): `"none"`.** See "Important Decisions" for the full cross-site-cookie rationale — without this override, login/session-restore silently breaks in production despite working perfectly in every local/test environment. |
| `RATE_LIMIT_STORAGE_URI` | no | `"memory://"` | slowapi backend — always in-process memory (no Redis exists anymore). |
| `RATE_LIMIT_AUTH` | no | `"10/minute"` | Auth endpoint rate limit. |
| `NEXT_PUBLIC_API_BASE_URL` | yes (frontend) | `"http://localhost:8000"` | Backend URL the browser calls. **Production value:** the deployed backend's Vercel URL. |

**Removed in the pivot (do not reintroduce, do not use):** `REDIS_URL`,
`MINIO_ENDPOINT`, `MINIO_ACCESS_KEY`, `MINIO_SECRET_KEY`, `MINIO_BUCKET`,
`MINIO_SECURE`.

Templates: `.env.example` (root, both backend+frontend vars),
`backend/.env.example` (backend-only — **as of this writing, this template
still does not list `COOKIE_SAMESITE`/`COOKIE_SECURE` production values;
those are currently only documented in README.md's deployment section, not
mirrored into the `.env.example` templates** — local dev doesn't need the
override since `localhost:3000`/`localhost:8000` are same-site), and
`frontend/.env.example`.

---

# Testing

### Unit tests (`backend/tests/unit/`)
- `test_security.py` — Argon2 hashing, JWT create/decode, tampered-token
  rejection, refresh-token hash determinism.
- `test_parser_extract.py` — PDF text-layer extraction, PDF OCR fallback
  (real tesseract invocation on generated fixture images — **this test
  requires tesseract-ocr to be installed in whatever environment runs the
  test suite**), DOCX, TXT, image OCR, unsupported-extension error.
- `test_parser_structured.py` — email/phone/name/years extraction, skill
  dictionary matching (aliases, case-insensitivity, substring
  false-positive avoidance), confidence scoring (OCR penalty, signal
  boosts).
- `test_embedder.py` — `FakeEmbedder` determinism, vector normalization,
  vocabulary-overlap-tracks-similarity property, `cosine_similarity` util
  (identical/orthogonal/zero-vector cases).
- `test_db_types.py` — `EmbeddingVector` round-trips correctly on SQLite
  (JSON fallback path only — the pgvector path is verified live against
  real Postgres, not in this hermetic test).

### Integration tests (`backend/tests/integration/`)
- `test_auth.py` — register/login/refresh/logout/reuse-detection/me, full
  cookie-attribute assertions.
- `test_readiness.py` — `/ready` returns `200` with `{"database": "ok"}`
  when the DB is reachable.
- `test_resumes.py` — upload→parse→candidate (full pipeline, asserts `200`
  not `202`), status retrieval, 404, auth-required, unsupported-type (415),
  oversized (413), idempotent re-upload.
- `test_search.py` — job creation embeds, search ranks the relevant resume
  first, org isolation (404 across orgs), permission requirement.
- `test_match.py` — score/skill-overlap/explanation computation, idempotent
  upsert, 404 for unknown job, permission requirement.

### Test infrastructure (`backend/tests/conftest.py`)
In-memory SQLite (`StaticPool`, single shared connection) built via
`Base.metadata.create_all` (**not** via Alembic). `FakeStorage` (in-memory
dict) monkeypatched over `app.core.storage.{put_bytes,get_bytes}`.
`FakeEmbedder` monkeypatched over `get_embedder` at both import sites that
resolve it directly (`app.services.resume_service` and
`app.services.job_service`). RBAC (10 permissions, 2 roles) and 7 test
skills seeded per-test. Rate limiter globally disabled
(`limiter.enabled = False`). Tests override the `get_db` FastAPI dependency
directly — **`app/db/session.py::get_engine()` is never invoked by the test
suite**, it is exclusively the production/asyncpg code path (this matters:
a recent fix to `get_engine()`'s pooling/connect_args, described below, was
safe to make precisely because tests don't touch it).

### Current status (last verified in this environment)
- **52 tests passing, 0 failing.**
- `ruff check .` — clean.
- `ruff format --check .` — clean.
- `mypy app` (strict mode) — clean, across 92 source files.
- This status was re-verified **after** the most recent uncommitted
  deployment fixes (the `session.py` pooling change and the
  `requirements.txt` torch pin) — both changes are confirmed not to have
  broken anything.
- **Live verification against real Postgres+pgvector** (a Docker container,
  standing in for Supabase — not a real Supabase project) has been
  performed multiple times: the full synchronous flow (register → upload →
  idempotent re-upload → candidate correctness → job creation → search
  ranking → match scoring) produces correct, hand-checked results.
- **Never tested:** anything against a real Supabase project, a real
  Vercel deployment, or an HTTP-level (live uvicorn server) run of the full
  synchronous flow (though the 52 hermetic integration tests do exercise
  the full ASGI request path, just against SQLite, not Postgres).

---

# Completed Work

### M0 — Foundations (walking skeleton)
Repo scaffolding, Docker Compose (Postgres+pgvector, Redis, MinIO — later
all removed in the pivot), FastAPI app factory, Next.js shell, CI
(ruff/mypy/pytest for backend, lint/typecheck/build for frontend),
structured logging, Trace-ID middleware, the Generation Engine abstraction
(only the Mock provider at this stage), `/health` endpoint, developer docs.
Established the modular-monolith layering (api → services → repositories →
models) and the response-envelope pattern (finalized in M1). Introduced the
provider-agnostic Generation Engine from day one (not retrofitted later) so
LLM vendor swaps are config-only.

### M1 — Identity & Authentication
Full identity domain: organizations, users, profiles, preferences, roles,
permissions, refresh_tokens, audit_logs. Register/login/refresh/logout
flows. Argon2id hashing, JWT access + rotating refresh cookie with reuse
detection, RBAC seeded via migration, rate limiting, CORS,
security-headers middleware, deep readiness check (DB +, at the time,
Redis — the Redis check was removed in the pivot), the `{data, meta:
{trace_id}}` response envelope, protected Next.js dashboard shell, client
auth context with silent session restore, `get_current_user`/
`require_permissions` dependencies, org-scoped repository base class.
Access token kept in-memory client-side (XSS-resistant); refresh token in
an httpOnly `SameSite=strict` cookie scoped to `/api/v1/auth`
(CSRF-resistant by construction, per ADR 0002). Refresh rotation with
family-based reuse detection: replaying an already-rotated refresh token
revokes the entire token family, forcing re-login (theft response). Every
new org's first user is auto-assigned `admin`.

### M2 — Resume Ingestion & Parsing
`Resume`, `Candidate`, `Skill`, `CandidateSkill` models. Object storage
abstraction (originally MinIO, replaced by Supabase Storage in the pivot —
interface unchanged). PDF/DOCX/TXT/image text extraction with OCR fallback.
Heuristic structured extraction (regex + first-non-empty-line name guess)
+ dictionary-based skill matching (48-entry dictionary, longest-match-first,
word-boundary regex, evidence snippets). Upload/status API. File-hash-based
upload deduplication. LLM-based extraction (the architecture's originally
envisioned "primary" strategy) was **deliberately deferred permanently** —
using the Mock provider to "extract" real candidate data would write
placeholder text into records, so only the rule/dictionary strategy was
ever built. `SkillDictionary.match()` established here is reused verbatim
for job descriptions in M4. **Bug found and fixed:** the storage key was
originally built from `resume.id` before the ORM object was flushed
(`mapped_column(default=uuid.uuid4)` only resolves at flush time) — fixed
by explicitly generating `id=uuid.uuid4()` at `Resume(...)` construction
time.

### M3 — Semantic Search
`Embedder` abstraction (`SentenceTransformerEmbedder` + `FakeEmbedder`).
Dual-dialect `EmbeddingVector` column type. `Job`, `JobEmbedding`,
`ResumeEmbedding` models + migration with native pgvector columns and HNSW
indexes. The (at-the-time still arq-based) resume worker task extended to
embed full/summary/skills chunks per candidate. `JobService` (create +
embed synchronously). `SearchService` + dialect-aware `search_similar()`
repository method. `POST /jobs`, `GET /jobs/{id}`, `POST /search`
endpoints. Default embedding model chosen as `all-MiniLM-L6-v2` (384-dim)
rather than a larger model, for CI/test speed. **No Model Registry table
was built** — models are versioned via a plain `model_version` string
column on each embedding row, a deliberate scope cut. Chunking limited to
`full`/`summary`/`skills` (no separate `experience` chunk, since no
structured work-history array exists).

### M4 — AI Resume Matching
`MatchResult` model + migration (one table, no batch-run wrapper).
`MatchService`: transparent weighted score = `0.5×semantic + 0.3×skill_overlap
+ 0.2×experience_alignment`. Skill overlap reuses `SkillDictionary` against
the job's `raw_text`. Experience alignment reuses `guess_years_experience()`
(made public/exported from the M2 parser module) against the job's
`raw_text`, compared to `candidate.years_experience`. Real Claude generation
provider added behind the existing Generation Engine. `POST /match`
endpoint, grounding the LLM prompt in already-computed facts only. **Bug
found and fixed:** the pgvector cosine-distance query (`Column.op("<=>")`)
needed an explicit `return_type=Float` — without it, SQLAlchemy inferred the
result column's type from the left operand (the vector column itself) and
tried to decode a scalar distance float as if it were a vector string,
raising `TypeError: 'float' object is not subscriptable`. Only surfaced
when tested against real Postgres (SQLite tests never exercised this code
path).

### "The Pivot" — Infrastructure Simplification (now committed, `8836a82`)
Complete removal of Docker Compose, Redis, ARQ workers, MinIO, and the job
queue abstraction. Supabase Storage replaces MinIO (same interface, new
implementation). The `parse_resume` arq task's logic was merged into
`ResumeService.upload_and_process()` — fully synchronous, single-transaction
(with a checkpoint-commit). `POST /api/v1/resumes` now returns `200` (was
`202`). Health checks and rate limiting simplified accordingly. Vercel
deployment config added (`backend/vercel.json`, `backend/api/index.py`,
`backend/requirements.txt`, `backend/.vercelignore`). Frontend's Docker-era
`output: "standalone"` removed. README completely rewritten.
`docs/ARCHITECTURE.md` given a "superseded" banner. **Two bugs found and
fixed during this pivot**: the checkpoint-commit bug (see "Why synchronous
processing was chosen" above), and a timezone-naive `sa.column()`/
`sa.table()` bulk-insert helper mismatch in the M1 and M2 migrations'
seed-data helpers (`created_at`/`updated_at` declared as bare `sa.DateTime`
instead of `sa.DateTime(timezone=True)`, causing an asyncpg `DataError` when
seeding against real Postgres — only surfaced against real Postgres, never
against SQLite).

### Post-pivot deployment-fix pass (this session, uncommitted — see "Current Git Status")
A pre-deployment audit was performed (see "Deployment" section above for
the full findings). Three deployment-only fixes were made:
1. `backend/app/db/session.py`: added `NullPool` + `connect_args=
   {"statement_cache_size": 0}` to the async engine — required for
   compatibility with Supabase's pgbouncer transaction pooler (see
   "Important Decisions").
2. `backend/requirements.txt`: pinned a CPU-only torch build to reduce
   Vercel function bundle size.
3. `README.md`: corrected a factual error (falsely claimed Vercel already
   has the system packages `pytesseract` needs), and documented the
   `COOKIE_SAMESITE=none`/`COOKIE_SECURE=true` requirement with full
   rationale, plus an honest note that OCR will not function on this
   deployment target.

All three changes were verified not to break the test suite, ruff, or mypy.

---

# Current Git Status

- **Branch:** `main`
- **Latest commit:** `8836a8271a1849825fa6e8664bb58736b905e30` —
  `"refactor: simplify infrastructure for ML-portfolio deployment"` (this is
  the pivot commit: 36 files changed, 2024 insertions, 874 deletions).
- **Uncommitted changes (working tree, not staged):**
  - `README.md` — modified (COOKIE_SAMESITE/COOKIE_SECURE documentation,
    OCR limitation note, corrected factual error about Vercel).
  - `backend/app/db/session.py` — modified (NullPool + statement_cache_size
    fix for pgbouncer compatibility).
  - `backend/requirements.txt` — modified (CPU-only torch pin).
- **Untracked files:**
  - `package-lock.json` (repo root) — **this is a stray/accidental file**,
    an essentially empty lockfile (`{"name": "AI Resume Intelligence
    Platform", "lockfileVersion": 3, "requires": true, "packages": {}}`),
    almost certainly produced by running `npm install` at the repo root by
    mistake instead of inside `frontend/` (which has its own, real,
    already-committed `package-lock.json`). **Do not commit this file.** It
    should either be deleted or left untracked/gitignored; it is not part
    of the project.

## Why the three modified files are left uncommitted
The user paused implementation immediately after these three fixes were
made and verified (tests/ruff/mypy all still green), specifically to
request this handoff document, **before** deciding whether to commit them.
No instruction has been given yet to commit. **Do not commit anything
without an explicit, fresh instruction to do so** — this includes these
three already-made fixes. When you do commit (once asked), stage only these
three files explicitly by path (never `git add -A`/`git add .`) to avoid
accidentally picking up the stray root `package-lock.json`.

---

# Important Decisions

Numbered for reference; "why" is included for every one so future
trade-off judgment calls can be made consistently.

1. **Modular monolith, not microservices.** Clean layering (api → services
   → repositories → models) so components *could* be extracted later,
   without doing so prematurely. Unchanged since M0.
2. **Response envelope** `{data, meta: {trace_id}}` for all success
   responses; errors are RFC 9457 `problem+json`. Consistent since M1.
3. **JWT access (in-memory client-side) + rotating refresh (httpOnly
   cookie)** — XSS/CSRF resistance without a server-side session store.
   Reuse triggers family-wide revocation.
4. **Argon2id** for password hashing (not bcrypt) — modern default.
5. **Cross-dialect `EmbeddingVector` type** — native pgvector on Postgres,
   JSON fallback on SQLite — lets the same ORM model definitions serve both
   production (Postgres via Alembic) and hermetic tests (SQLite via
   `create_all`), without ever running Alembic against SQLite.
6. **Lazy singletons everywhere** (`get_settings()`, `get_engine()`/
   `get_sessionmaker()`, `get_embedder()`, `get_generation_engine()`) —
   nothing expensive happens at import time. This is what makes hermetic
   testing *and* serverless cold starts both practical.
7. **Provider-agnostic Generation Engine** — `mock` is always the safe
   zero-config default; `claude` is a real, working second implementation,
   added specifically to make the "LLM integration" portfolio claim genuine.
8. **Provider-agnostic Embedder** — same pattern; `FakeEmbedder` uses a
   hashing-trick bag-of-words (not pure random hashing) so it's still
   *meaningfully* testable while remaining 100% offline/deterministic.
9. **LLM explanations are strictly grounded** — the LLM only ever narrates
   pre-computed facts; never the source of the facts themselves. Load-
   bearing design principle carried through every milestone.
10. **Match score is a transparent weighted sum**, not a black-box model —
    explainability treated as a first-class product requirement.
11. **Skill/JD extraction code is shared** — `SkillDictionary.match()` and
    `guess_years_experience()` used verbatim for both resumes and job
    descriptions. No parallel JD-parsing pipeline.
12. **Deliberately-skipped infrastructure** (per explicit "prioritize ML
    over infra" instruction): no Model Registry, Feature Store, Prompt
    Registry, Evaluation Framework, RAG-pipeline infra, Observability DB
    table. The `app/ml/{registry,rag,eval,features,explain}/` packages are
    empty placeholders with docstrings, not built features. This is
    intentional — do not treat their emptiness as unfinished work to
    complete unprompted.
13. **`MatchResult` simplified to one table** (not two-table batch-run
    design) — direct candidate-vs-job matches only, computed on demand.
14. **`Job` model trimmed** — no `job_skills` table, no structured JD
    parsing; skills/years derived on the fly from `raw_text`.
15. **Idempotent upload via file-hash dedup** — re-uploading identical
    bytes returns the existing (already-`parsed`) record without
    reprocessing; a previously-`failed` upload is retried.
16. **Explicit `id=uuid.uuid4()` at construction time**, not relying on the
    ORM column default (which only resolves at flush) — required whenever
    the id is needed *before* the first flush (e.g. building a storage key).
17. **Commit-before-risky-work checkpointing** — the "parsing" status
    transition is committed *before* the parse/embed logic runs, so a
    failure's `rollback()` can't undo the resume row's own existence.
18. **Dialect-aware vector search** — native pgvector `<=>` (with explicit
    `return_type=Float`) in production; Python brute-force cosine fallback
    only for SQLite-backed tests. The fallback is test-only, not a "real"
    implementation choice.
19. **THE PIVOT: synchronous over asynchronous, infra-minimal over
    scalable** — the single biggest architectural decision in the
    project's history, explicitly re-prioritized by the user mid-project
    for the "portfolio, not SaaS" goal. Treated as final/current, not
    provisional.
20. **Two separate Vercel projects** (not a monorepo build trick) for
    frontend and backend — simplest standard pattern.
21. **`requirements.txt` alongside `pyproject.toml`** — accepted
    duplication because Vercel's Python builder needs it; documented as
    requiring manual sync, with one now-documented deliberate exception
    (the CPU-only torch pin, decision #24 below).
22. **The sentence-transformers/Vercel size-limit risk was surfaced, not
    hidden** — documented in the README as a known trade-off with a
    mitigation path, not silently claimed to definitely work.
23. **User explicitly kept the backend on Vercel despite a documented
    recommendation to move it to Render.** Presented with clear evidence
    that OCR cannot function on Vercel's Python runtime and that the
    torch/sentence-transformers bundle may not fit the function size limit,
    the user chose "keep Vercel anyway" via an explicit multiple-choice
    decision. **This is a final, informed, user-owned decision as of this
    writing — respect it. Do not unilaterally migrate hosting providers.**
    If circumstances change (e.g. a real deployment attempt fails
    outright), raise it with the user again rather than silently acting.
24. **CPU-only torch pin in `requirements.txt` (not `pyproject.toml`)** —
    a narrow, deliberate, documented exception to the "keep both files in
    sync" rule, added specifically to reduce Vercel function bundle size;
    local dev doesn't need or want this constraint.
25. **`connect_args={"statement_cache_size": 0}` + `NullPool` on the async
    engine** — required because Supabase's recommended Transaction pooler
    runs pgbouncer in transaction mode, which is incompatible with
    asyncpg's client-side prepared-statement cache (a statement prepared on
    one pooled connection can be replayed against a different backend
    connection under pgbouncer, raising `DuplicatePreparedStatementError`).
    This bug would not have been caught by any testing performed so far
    (hermetic tests use SQLite and never touch this code path at all; the
    local Docker-Postgres verification connects directly, with no pgbouncer
    in front of it) — it would only have surfaced against a real Supabase
    project under concurrent load. Confirmed safe (tests still 52/52
    passing) because `app/db/session.py::get_engine()` is exclusively the
    production code path — no test exercises it.
26. **`COOKIE_SAMESITE=none` + `COOKIE_SECURE=true` required in
    production** (not the code defaults of `strict`/`False`) — because the
    frontend and backend are two separate Vercel projects on different
    `*.vercel.app` subdomains, which browsers treat as different *sites*
    (not merely different origins on the same site) per the Public Suffix
    List (`vercel.app` itself is on that list, similar to `github.io`). The
    default `SameSite=strict` cookie would never be sent by the browser on
    the cross-site `fetch(..., {credentials: "include"})` calls the
    frontend makes to the backend, silently breaking login/session-restore
    in production while working perfectly in every local/test environment
    (where frontend and backend both live under `localhost`, which *is*
    same-site). This is a pure environment-variable fix — no code change
    was needed, since both `cookie_samesite` and `cookie_secure` were
    already read from `Settings` rather than hardcoded.

---

# Known Issues

### Confirmed bugs, already fixed (kept here for institutional memory — do not "re-fix" these, they are resolved)
1. Resume storage-key collision from reading an ORM-default UUID before
   `flush()` (M2-era) — fixed via explicit `id=uuid.uuid4()`.
2. pgvector scalar/vector type confusion (missing `return_type=Float`) —
   fixed in `ResumeEmbeddingRepository._search_postgres`.
3. Timezone-naive seed-migration bulk_insert helper columns in the M1 and
   M2 migrations — fixed in both migration files.
4. Rollback-wipes-the-resume-row bug (found during the pivot) — fixed via
   the checkpoint-commit pattern.
5. asyncpg + pgbouncer prepared-statement incompatibility — fixed via
   `NullPool` + `statement_cache_size=0` (uncommitted, see "Current Git
   Status").

### Open issues / not yet resolved
1. **Deployment blocker candidate — OCR on Vercel.** `pytesseract` requires
   the system `tesseract-ocr` binary, which cannot be installed on Vercel's
   Python serverless runtime. OCR-dependent resume uploads will fail
   parsing (gracefully — `status=failed`, not a crash) in the current
   deployment plan. **User-accepted risk, not a bug to silently fix** — see
   decision #23.
2. **Deployment blocker candidate — function size.** Even after pinning
   CPU-only torch, the combined bundle (`torch` + `transformers` +
   `sentence-transformers` + `pymupdf` + `pillow` + `numpy`) may still
   exceed Vercel's serverless function size limit. Unverified until a real
   deployment is attempted — no confirmed measurement exists.
3. **Never tested against real Supabase or real Vercel.** All verification
   to date is against a local Docker Postgres container (standing in for
   Supabase) and the hermetic SQLite-based pytest suite. The pgbouncer
   compatibility fix (decision #25) is itself unverified against a real
   Supabase pooler — it is a well-documented pattern applied defensively,
   not something observed failing and then fixed in this project.
4. **HTTP-level (live uvicorn) verification of the synchronous flow** was
   started in an earlier session but never completed (interrupted before
   the server was started). The 52 hermetic integration tests do exercise
   the full ASGI request path, just against SQLite, not Postgres — so this
   gap is low-risk but not zero-risk.
5. **Stale Docker containers may exist on the original development
   machine** (`airesumeintelligenceplatform-{backend,worker,postgres,redis,
   minio}-1`), orphaned since `docker-compose.yml` was deleted. Not
   touched, per the project's "don't take destructive action without being
   asked" norm — this may or may not be relevant depending on what machine
   you are now running on.
6. **`backend/requirements.txt` has no automated sync with
   `pyproject.toml`.** Manual diffing required whenever a dependency
   changes. One deliberate, documented divergence already exists (the
   torch CPU pin — decision #24); do not "fix" that divergence by removing
   it.
7. **`app/db/session.py` has a dead `get_session()` function**, duplicated
   by `app/api/deps.py::get_db`, unused anywhere, pre-existing since M0.
   Low-priority cleanup, explicitly out of scope unless asked.
8. **No frontend UI for M2–M4 features.** Resumes, jobs, search, and match
   are fully functional via the API but have zero corresponding frontend
   UI — only auth/dashboard pages exist. `frontend/src/lib/api/client.ts`
   has no functions for these endpoints yet.
9. **In-memory rate limiting doesn't persist across serverless cold
   starts/instances** — acceptable and documented for a demo, not a "real"
   rate limit in a multi-instance/serverless environment. No Redis-backed
   alternative exists anymore by design (see decision #19).
10. **`EMBEDDING_DIMENSION` is a manually-maintained config value**, not
    auto-detected from the model. Changing `EMBEDDING_MODEL` without also
    updating `EMBEDDING_DIMENSION` (and writing a new migration) will
    silently produce wrong-shaped vectors or runtime errors.
11. **Stray root-level `package-lock.json`** — untracked, empty, almost
    certainly accidental (see "Current Git Status"). Should not be
    committed; consider deleting it or asking the user whether to remove
    it.
12. **`backend/.env.example` does not yet mirror the
    `COOKIE_SAMESITE`/`COOKIE_SECURE` production guidance** that now lives
    in `README.md` — a reader who only looks at the `.env.example` template
    (rather than the deployment section of the README) could miss this.
    Not yet fixed; flagged here as a small documentation gap.

### Intentionally simplified (not bugs — deliberate scope decisions, see "Project Goal" and "Important Decisions")
- No Model Registry, Feature Store, Prompt Registry, Evaluation Framework,
  RAG-pipeline infra, or Observability DB table.
- No LLM-based structured extraction (regex/dictionary only).
- No job-skills structured table; job skills/years derived on the fly.
- `MatchResult` has no batch-run tracking.
- No "join an existing organization" invite flow.
- No background jobs of any kind (the entire point of the pivot).

---

# Recommended Next Steps

In priority order:

1. **Do not commit anything until explicitly asked.** The three
   deployment-fix files described in "Current Git Status" are ready to
   commit whenever the user asks; stage them by explicit path, never with
   `git add -A`/`git add .` (to avoid the stray root `package-lock.json`).
2. **When asked to proceed with deployment**, follow the "Deployment steps
   once a real Supabase/Vercel are available" checklist in the "Deployment"
   section above, one step at a time, waiting for the user between steps
   (this was an explicit process requirement from the user in this
   project — deployment guidance should be interactive/incremental, not a
   single info-dump).
3. **After a real deployment attempt**, the two things most likely to need
   attention are: (a) whether the backend function actually deploys within
   Vercel's size limit (open issue #2 above — if it fails, raise the
   Render/Fly.io alternative again rather than silently switching), and
   (b) whether the `COOKIE_SAMESITE=none`/`COOKIE_SECURE=true`
   configuration actually makes login/session-restore work end-to-end
   across the two separate Vercel domains (this is a well-reasoned fix but
   has not been observed working against real deployed URLs yet).
4. **Verify the `statement_cache_size=0`/`NullPool` fix** against the real
   Supabase transaction pooler once it's reachable — this was applied
   defensively based on well-documented asyncpg+pgbouncer incompatibility,
   not from an observed failure in this project, so real-world
   confirmation is still worthwhile.
5. **Consider frontend UI work** for resumes/jobs/search/match only if
   explicitly requested — this is a substantial scope addition (currently
   zero lines of frontend code touch these features) and is not implied by
   "get the demo deployed."
6. **Low-priority cleanup**, only if asked: remove the dead
   `app/db/session.py::get_session()` function; delete or gitignore the
   stray root `package-lock.json`; mirror the `COOKIE_SAMESITE`/
   `COOKIE_SECURE` guidance into `backend/.env.example`.
7. **Do not add a live Claude API smoke test, new ML features, or any
   refactor** unless explicitly requested — the user's most recent
   instruction was explicit: "Do NOT add any new features. Do NOT refactor
   working code. Do NOT optimize architecture." This constraint should be
   treated as still in force until the user says otherwise.

---

# Handoff Notes for GPT

## Things you should NOT change without being explicitly asked
- **Do not migrate the backend off Vercel** (to Render, Fly.io, or
  anywhere else), even though it was recommended and has known risks — the
  user made an explicit, informed choice to stay on Vercel (decision #23).
- **Do not "complete" the empty `app/ml/{registry,rag,eval,features,
  explain}/` packages** — their emptiness is intentional (decision #12),
  not unfinished work.
- **Do not add LLM-based resume/job structured extraction** — deliberately
  rejected since M2 to avoid writing Mock-provider placeholder text into
  real records (Project Goal §3).
- **Do not remove the CPU-only torch pin** in `requirements.txt`, and don't
  "fix" its divergence from `pyproject.toml` by deleting it — it's a
  deliberate, documented exception (decision #24).
- **Do not change `cookie_samesite`/`cookie_secure` defaults in
  `app/core/config.py`** — the *code* defaults (`strict`/`False`) are
  correct for local dev; only the *deployed environment's variables*
  should override them to `none`/`true`. Changing the code defaults would
  break local dev's stricter, more secure posture for no benefit.
- **Do not commit any changes without an explicit, fresh instruction to
  commit** — this applies right now to the three uncommitted files listed
  in "Current Git Status," and to any future work.
- **Do not run `git add -A` or `git add .`** — always stage explicit file
  paths, to avoid picking up the stray root `package-lock.json` or any
  other accidental file.
- **Do not add new features, refactor working code, or "optimize"
  architecture** unless the user's current request explicitly calls for
  it — the most recent standing instruction from the user was explicit
  about this, in the context of the deployment phase, and should be
  treated as the default posture until superseded.

## Things you should verify before making changes
- **Before touching `app/db/session.py`**, re-confirm (e.g. via
  `grep`/reading `tests/conftest.py`) that tests still override `get_db`
  directly rather than calling `get_engine()` — this was true at the time
  of writing and is what made the pgbouncer fix safe to apply without
  breaking any test, but re-verify if conftest.py has changed since.
- **Before touching anything in `requirements.txt` or `pyproject.toml`**,
  diff them line-by-line first — they are supposed to be in sync except for
  the one documented torch-pin exception; an unexplained divergence
  anywhere else is a bug to flag, not silently accept or silently fix.
- **Before assuming Vercel's Python runtime behaves any particular way**
  (size limits, timeout limits, system package availability), remember that
  none of this has been empirically confirmed in this project yet — the
  audit findings in "Deployment" are based on general knowledge of Vercel's
  documented constraints and on recovering the project's own pre-pivot
  Dockerfile as evidence of the OCR dependency, not on an actual failed/
  successful deployment. Treat any further claims about Vercel's exact
  limits with the same caution, and prefer verifying empirically once a
  real deployment is possible.
- **Before editing any Alembic migration file that has already been
  applied** anywhere (including the local Docker Postgres verification
  environment), remember migrations are meant to be additive/forward-only
  in a real deployment — don't edit historical migrations in place once a
  real Supabase project has run them; write a new migration instead.
- **Before changing anything under `app/ml/`**, re-check whether the
  change is "new ML feature" (out of scope right now, per the user's
  standing instruction) versus "deployment-only fix" (in scope). The
  `EmbeddingVector`/dialect-aware search code, in particular, looks like ML
  code but is actually deployment/infra plumbing.

## Things that were intentionally simplified (do not treat as bugs to fix)
See "Project Goal" §1–8, "Important Decisions" #12–14, and "Known Issues"
final section — in summary: no Model Registry/Feature Store/Prompt
Registry/Eval Framework/RAG infra, no LLM-based extraction, no job-skills
table, single-table `MatchResult`, no org-invite flow, no background jobs.

## Coding conventions observed in this repo
- **No comments explaining *what* code does** — identifiers are named
  clearly enough. Comments (which do exist throughout this codebase) are
  reserved for *why* — a non-obvious constraint, a workaround for a
  specific bug, a design rationale that isn't visible from the code alone.
  Follow this convention in any new code.
- **Lazy singletons** for anything expensive or environment-dependent
  (`get_settings()`, `get_engine()`, `get_embedder()`,
  `get_generation_engine()`) — never do expensive/environment-dependent
  work at module import time.
- **Provider abstractions via `Protocol` + a registry dict + a lazy
  singleton accessor** is the established pattern for anything that needs
  a swappable implementation (see `ml/embedder/`, `ml/generation/`) — follow
  this pattern if adding another swappable provider.
- **Org-scoping is enforced at the repository layer**
  (`OrgScopedRepository`), not ad-hoc in services/routers — any new
  data-access code touching org-scoped tables should go through/extend this
  pattern, not bypass it.
- **RFC 9457 `problem+json` for all errors**, `{data, meta: {trace_id}}`
  envelope for all success responses — any new endpoint must follow this.
- **Strict typing**: `mypy --strict` is enforced in CI; any new code must
  pass it cleanly.
- **`ruff` (lint + format)** is enforced in CI; run `ruff check .` and
  `ruff format --check .` before considering backend work done.

## Repository conventions
- `backend/pyproject.toml` is the single source of truth for backend
  dependencies and tool config; `backend/requirements.txt` is a
  Vercel-specific derived artifact that must be manually kept in sync
  (with the one documented exception).
- Alembic migrations are the *only* source of truth for schema — there are
  no hand-written SQL files anywhere in the project. New schema changes
  must be new Alembic revisions.
- Tests never run Alembic migrations — they build schema via
  `Base.metadata.create_all` against in-memory SQLite. This means SQLite-
  incompatible schema features (like `pgvector.sqlalchemy.Vector` used
  directly, as opposed to through `EmbeddingVector`) must never be used
  directly in `app/models/` — always go through the dialect-aware
  `EmbeddingVector` type if the column needs to exist in both a migration
  and a hermetic test.

## Testing workflow
```bash
cd backend
pip install ".[dev]"          # or use an existing venv, e.g. .venv-verify
                                # if present in the environment
ruff check .
ruff format --check .
mypy app
pytest -q
```
All four must be clean/passing before considering any backend change done.
Current baseline (as of this document): 52 tests passing, ruff clean, mypy
clean across 92 source files.

```bash
cd frontend
npm install
npm run lint
npm run build   # or the project's equivalent typecheck/build command
```

## Commit workflow
- **Never commit without an explicit, fresh instruction to do so.**
- When committing, stage explicit file paths (never `git add -A`/`git add
  .`), review `git status`/`git diff` first, and never include the stray
  root `package-lock.json`.
- Prefer creating new commits over amending existing ones, per the
  project's general git safety norms.
- Recent commit message style (see `git log`): short, present/imperative-
  tense summary line (`refactor: ...`, `feat: ...`, `chore: ...`) followed
  by a blank line and a longer explanatory body covering the *why*, not
  just the *what*. Follow this style for consistency.

---

# Final Context

**What this is:** a fully-functional, well-tested ML/NLP portfolio project
(FastAPI + SQLAlchemy + Alembic + Supabase Postgres/pgvector/Storage +
Sentence-Transformers + optional real Claude LLM), demonstrating resume
parsing, OCR, embeddings, semantic search, and hybrid AI matching, wrapped
in a minimal Next.js frontend that currently only covers auth/dashboard (no
UI yet for the ML features themselves — API only).

**What stage it's at:** all feature work (M0–M4) is done and committed
(`8836a82` is the latest commit — this includes the full infrastructure
pivot to Supabase+Vercel+synchronous processing). A pre-deployment audit
has just been completed. Three small, verified, deployment-only bug fixes
(pgbouncer/asyncpg compatibility in `session.py`, a CPU-only torch pin in
`requirements.txt`, and corrected/expanded deployment documentation in
`README.md`) are sitting **uncommitted** in the working tree, awaiting the
user's go-ahead to commit. **No live deployment has been attempted yet.**

**What's decided and should not be re-litigated:** backend stays on Vercel
despite documented OCR-breaks-in-production and function-size risks — this
was an explicit, informed user choice, not an oversight. The project stays
firmly scoped as a portfolio piece, not a production SaaS — do not add
MLOps infrastructure (registries, feature stores, eval frameworks) or
"harden" it toward production-readiness unless specifically asked; that
would work against the project's actual goal.

**What to do next, if not told otherwise:** wait for explicit instructions.
If asked to deploy, follow the "Deployment steps once a real Supabase/Vercel
are available" checklist one step at a time, waiting for the user between
each step. If asked to commit, stage exactly the three modified files
listed under "Current Git Status" by explicit path. If asked anything about
frontend UI for resumes/jobs/search/match, be aware that literally zero
frontend code exists for these yet (`frontend/src/lib/api/client.ts` would
need new functions added, following its existing `request<T>()` pattern) —
confirm scope before starting, since it's a substantial addition, not a
small fix.
