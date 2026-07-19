# Talent Intelligence Platform — Software Design Document

**Status:** Architecture Review (pre-implementation)
**Audience:** Engineering, ML, Product
**Document owner:** Platform Engineering
**Version:** 0.2 (revised after design review)

> This is a design document only. It contains no implementation code. Every non-trivial decision below is presented as a trade-off with a recommendation and justification. Where the brief specified a technology, this document either confirms it or argues for a deviation explicitly.

> **Revision 0.2 — design-review additions.** This revision keeps the modular-monolith + async-worker foundation unchanged and layers in eight capabilities identified in review: a provider-agnostic **Generation Engine** (§21), a **Model Registry** (§22), a **Feature Store** (§23), an explicit **RAG pipeline** (§24), an **AI Hiring Copilot** (§25), first-class **Prompt Versioning** (§26), an **Evaluation Framework** (§27), and an **Observability layer** (§28). Existing sections (§2 component diagram, §3 folders, §6 schema, §8 ML pipeline, §12 LLM flow, §16 endpoints, Appendix A) were updated in place to integrate these; the rest stand as written.

> **⚠️ Superseded by a later pivot — see [README.md](../README.md) for the current architecture.**
> This document captures the original enterprise-SaaS design exploration (Docker Compose, Redis,
> arq background workers, MinIO, multi-tenant RBAC at production scale). The project's goal later
> changed to an ML-portfolio demonstration: the deployment target is now **Vercel + Supabase**,
> infrastructure-only components (job queue, cache, self-hosted object storage) were removed, and
> the resume upload → parse → embed pipeline runs **synchronously in one request** instead of via
> a background worker. The ML/NLP substance described here — embeddings, pgvector search, hybrid
> ranking, LLM-grounded explanations — is unchanged and fully implemented; only the transport and
> hosting infrastructure simplified. Kept for its record of the trade-off reasoning and as a
> portfolio artifact showing the design evolution from "designed for scale" to "simplified for a
> focused demo."

---

## 0. Product framing (why the architecture looks the way it does)

The Talent Intelligence Platform is a recruiter-facing SaaS product. A recruiter uploads a set of candidate resumes and one or more job descriptions (JDs), and the platform performs **semantic matching, ranking, gap analysis, and AI-assisted synthesis** (recruiter reports, interview questions, comparisons). The core loop is:

> ingest → parse → structure → embed → index → retrieve/rank → explain → generate → present

Two workload classes fall out of this, and they drive nearly every architectural choice:

| Class | Examples | Characteristics | Handling |
|---|---|---|---|
| **Interactive / low-latency** | search, ranking, viewing a candidate | < 500 ms p95, synchronous, read-heavy | request/response, cached |
| **Deferred / heavy** | parsing a 20-page PDF, embedding a batch, generating a report | seconds to minutes, CPU/GPU-bound or LLM-bound, must not block the request thread | background workers + job status |

Keeping these two classes physically separate (API process vs worker process) is the single most important structural decision in this design. Everything else follows from it.

---

## 1. Overall system architecture

**Recommended style for v1: a modular monolith backend + separated async workers, not microservices.**

### Trade-off

| Option | Pros | Cons |
|---|---|---|
| **Microservices** (parser svc, embed svc, rank svc, LLM svc…) | independent scaling, tech heterogeneity, team autonomy | network overhead, distributed transactions, ops burden, painful for a solo/small team, premature for unknown load |
| **Modular monolith** (one deployable API, strict internal module boundaries) + **async worker pool** | one deploy, in-process calls, easy local dev, refactor-friendly; boundaries enforced by package structure not network | one scaling unit for the API tier; must be disciplined about module coupling |

**Recommendation: modular monolith + workers.** At portfolio/startup-seed scale, microservices are a liability, not a signal of seniority — the senior move is to build clean *module* boundaries that could later be *extracted* into services without rewrites. We enforce the boundaries in code (a `services/` layer with no cross-imports of each other's internals, dependency-injected repositories) so extraction is mechanical later. The worker tier is already a separate process, so the heaviest components are pre-split.

### Physical topology (v1, Docker Compose)

```
┌──────────────────────────────────────────────────────────────────┐
│                          Client (browser)                          │
│                 Next.js (SSR/CSR) + shadcn/ui                       │
└───────────────┬────────────────────────────────────────────────────┘
                │ HTTPS (JSON REST)
                ▼
        ┌───────────────┐        reverse proxy / TLS
        │    Nginx /     │  ◄── (Caddy or Traefik alternative)
        │  Traefik edge  │
        └───────┬────────┘
                │
        ┌───────▼────────────────────────┐
        │        FastAPI API tier          │  stateless, horizontally scalable
        │  (routers → services → repos)    │
        └───┬─────────┬─────────┬─────────┘
            │         │         │
     ┌──────▼───┐ ┌───▼────┐ ┌──▼──────────┐
     │ Postgres │ │ Redis  │ │ Object store │
     │ +pgvector│ │(cache, │ │ (S3/MinIO)   │
     │          │ │ queue) │ │ raw files    │
     └──────────┘ └───┬────┘ └──────────────┘
                      │ job queue
              ┌───────▼──────────┐
              │  Worker pool      │  parsing, embedding, LLM jobs
              │  (arq/Celery)     │  runs ML models + calls LLM API
              └───────┬──────────┘
                      │
              ┌───────▼──────────┐
              │ LLM provider      │  Claude API (generation)
              │ (external)        │
              └──────────────────┘
```

Local embedding models load **inside the worker process**, not the API process — the API stays lightweight and fast to boot/scale; only workers need the heavy PyTorch/transformers footprint.

---

## 2. High-level component diagram

```
┌─────────────────────────────────────────────────────────────────────┐
│                            FRONTEND (Next.js)                          │
│  Pages/Routes        Feature modules            Shared UI              │
│  - /login            - upload                   - shadcn components    │
│  - /dashboard        - candidates               - data-table          │
│  - /jobs/[id]        - search                   - charts              │
│  - /candidates/[id]  - reports                  - auth context        │
│                      - comparison               - api client (fetcher) │
└───────────────────────────────┬───────────────────────────────────────┘
                                 │ REST + JWT
┌────────────────────────────────▼──────────────────────────────────────┐
│                          BACKEND API (FastAPI)                          │
│                                                                         │
│  API layer (routers)   → thin, validation, auth, DTO mapping           │
│        │                                                                │
│  Service layer         → business logic, orchestration, transactions   │
│   ┌────┴──────────────────────────────────────────────────────┐        │
│   │ AuthService  IngestService  SearchService  RankingService  │        │
│   │ ReportService  GapService  InterviewService  CompareSvc    │        │
│   └────┬──────────────────────────────────────────────────────┘        │
│        │                                                                 │
│  Domain / ML abstractions                                               │
│   ┌────┴─────────────────────────────────────────────────────┐         │
│   │ Parser  Embedder  VectorIndex  Ranker  Reranker  Explainer│         │
│   │ GenerationEngine(§21)  ModelRegistry(§22)  FeatureStore(§23)│        │
│   │ Retriever/ContextBuilder(§24)  PromptRegistry(§26)          │        │
│   │ Evaluator(§27)                                              │        │
│   └────┬─────────────────────────────────────────────────────┘         │
│        │                                                                 │
│  Cross-cutting: Observability(§28) — metrics/traces/cost on every call  │
│        │                                                                 │
│  Repository layer      → DB access (SQLAlchemy), no business logic      │
│        │                                                                 │
└────────┼─────────────────────────────────────────────────────────────┘
         │
   ┌─────┴──────┬───────────┬──────────────┐
   ▼            ▼           ▼              ▼
Postgres    pgvector     Redis        Object store
(entities) (embeddings) (cache+queue)  (raw files)

         ▲ async jobs
         │
┌────────┴──────────────────────────────────────────┐
│                 WORKER TIER (arq)                    │
│  parse_resume  embed_batch  generate_report          │
│  gap_analysis  interview_questions  reindex          │
│  copilot_answer  run_eval                             │
│  (ModelRegistry loads models; calls GenerationEngine) │
└──────────────────────────────────────────────────────┘
```

The **ML abstractions row is the reusable core**: `Embedder`, `VectorIndex`, `Ranker`, `LLMClient`, `Explainer` are interfaces with swappable implementations. Services depend on the interface, never the concrete model. This is what makes the ML side maintainable and testable (fakes in tests, real models in prod).

---

## 3. Folder structure

```
talent-intelligence-platform/
├── docker-compose.yml
├── docker-compose.override.yml         # local dev
├── .github/workflows/                  # CI/CD
│   ├── backend-ci.yml
│   ├── frontend-ci.yml
│   └── deploy.yml
├── docs/
│   ├── ARCHITECTURE.md                 # this document
│   ├── adr/                            # architecture decision records
│   └── api/                            # exported OpenAPI spec
│
├── backend/
│   ├── pyproject.toml
│   ├── Dockerfile
│   ├── alembic/                        # DB migrations
│   ├── app/
│   │   ├── main.py                     # FastAPI app factory
│   │   ├── core/                       # config, logging, security, exceptions
│   │   │   ├── config.py               # pydantic-settings
│   │   │   ├── security.py             # jwt, hashing
│   │   │   ├── logging.py
│   │   │   └── errors.py
│   │   ├── api/
│   │   │   ├── deps.py                 # DI: db session, current_user
│   │   │   └── v1/
│   │   │       ├── routers/            # one file per resource
│   │   │       │   ├── auth.py
│   │   │       │   ├── resumes.py
│   │   │       │   ├── jobs.py
│   │   │       │   ├── search.py
│   │   │       │   ├── rankings.py
│   │   │       │   ├── reports.py
│   │   │       │   └── ...
│   │   │       └── schemas/            # pydantic request/response DTOs
│   │   ├── services/                   # business logic (orchestration)
│   │   ├── ml/                         # ML abstractions + implementations
│   │   │   ├── embedder/
│   │   │   ├── parser/
│   │   │   ├── ranking/
│   │   │   ├── generation/             # §21 Generation Engine (provider-agnostic)
│   │   │   │   ├── engine.py           #   GenerationEngine facade
│   │   │   │   ├── base.py             #   GenerationProvider protocol
│   │   │   │   └── providers/          #   claude.py openai.py gemini.py
│   │   │   │                           #   ollama.py mock.py
│   │   │   ├── registry/               # §22 Model Registry
│   │   │   ├── features/               # §23 Feature Store (extractors + client)
│   │   │   ├── rag/                    # §24 retriever, context builder
│   │   │   ├── explain/
│   │   │   └── eval/                   # §27 Evaluation Framework
│   │   │       ├── ranking_metrics.py  #   MRR, NDCG, P@K, R@K
│   │   │       ├── prompt_eval.py
│   │   │       ├── hallucination.py
│   │   │       └── runner.py
│   │   ├── observability/              # §28 metrics, tracing, cost meter
│   │   ├── repositories/               # data access
│   │   ├── models/                     # SQLAlchemy ORM models
│   │   ├── workers/                    # arq task definitions
│   │   └── db/                         # session, base
│   ├── prompts/                        # §26 versioned prompt assets (NOT inline)
│   │   ├── recruiter_report/
│   │   │   ├── v1.yaml
│   │   │   └── v2.yaml
│   │   ├── gap_analysis/
│   │   ├── interview_questions/
│   │   ├── resume_optimization/
│   │   └── copilot_answer/
│   ├── datasets/                       # §27 benchmark/eval datasets (versioned)
│   │   ├── ranking/golden_labels.jsonl
│   │   └── prompts/eval_cases.jsonl
│   └── tests/
│       ├── unit/
│       ├── integration/
│       ├── e2e/
│       └── eval/                       # §27 regression tests over metrics
│
└── frontend/
    ├── package.json
    ├── Dockerfile
    ├── next.config.ts
    ├── src/
    │   ├── app/                        # Next.js App Router
    │   │   ├── (auth)/login/
    │   │   ├── (dashboard)/
    │   │   │   ├── dashboard/
    │   │   │   ├── jobs/[id]/
    │   │   │   ├── candidates/[id]/
    │   │   │   └── compare/
    │   │   └── layout.tsx
    │   ├── components/
    │   │   ├── ui/                     # shadcn primitives
    │   │   └── features/               # feature-specific composites
    │   ├── lib/
    │   │   ├── api/                    # typed API client (generated from OpenAPI)
    │   │   ├── auth/
    │   │   └── utils/
    │   ├── hooks/
    │   └── types/                      # shared TS types (generated)
    └── tests/
```

**Key rule:** dependencies flow **downward only** — `routers → services → ml/repositories`. A router never touches the DB directly; a repository never contains business logic; the ML layer never imports FastAPI. This keeps the ML core portable and unit-testable without a web server.

---

## 4. Backend architecture

### Layered / clean architecture

1. **API layer (routers)** — HTTP concerns only: routing, request validation (Pydantic), auth dependency, response serialization, HTTP status codes. Thin. No business logic.
2. **Service layer** — use-case orchestration, transaction boundaries, cross-entity workflows. This is where "rank candidates for job X" lives. Services are plain classes/functions, framework-agnostic.
3. **ML abstraction layer** — `Embedder`, `Parser`, `VectorIndex`, `Ranker`, `Reranker`, `LLMClient`, `Explainer` as protocols/ABCs with concrete implementations. Swappable and independently testable.
4. **Repository layer** — SQLAlchemy queries behind interfaces. One repo per aggregate.
5. **Infrastructure** — DB session management, Redis, object storage, external LLM.

### Sync vs async, and where models live

- FastAPI runs **async**. DB access uses **async SQLAlchemy** (`asyncpg`). CPU-bound ML never runs in the API event loop.
- **Heavy ML (embedding, parsing, generation) executes in the worker tier.** The API enqueues a job and returns `202 Accepted` with a job id; the client polls a status endpoint or subscribes via SSE.
- Light, cached inference (e.g., embedding a single short search query) *may* run in the API via a small `run_in_threadpool` call, but the default is: heavy → worker.

### Background job system — trade-off

| Option | Pros | Cons | Verdict |
|---|---|---|---|
| **Celery** | mature, huge ecosystem, flexible | sync-first, heavier config, Python-async friction | fallback |
| **arq** | async-native (fits FastAPI/asyncio), tiny, Redis-backed | smaller community | **recommended** |
| **RQ** | dead simple | sync, limited scheduling | no |
| FastAPI `BackgroundTasks` | zero infra | runs in API process, dies with request, no retries/visibility | insufficient — only for fire-and-forget notifications |

**Recommendation: arq** — async-native match to the stack, Redis you already run for caching, first-class retries and job status. Celery is the escape hatch if we ever need complex routing/priorities.

### Configuration & error handling

- `pydantic-settings` for typed config from env; fail fast on missing required vars at boot.
- One global exception handler mapping domain exceptions → RFC 9457 (`application/problem+json`) responses. No leaking stack traces to clients.
- Structured JSON logging with a per-request correlation id propagated to workers.

---

## 5. Frontend architecture

- **Next.js App Router + TypeScript + Tailwind + shadcn/ui**, per stack.
- **Rendering strategy:** authenticated dashboard pages are primarily **client components with server-side data fetching via route handlers / server actions** where they add value. Public/marketing pages (login, landing) can be static/SSR. Rationale: the dashboard is highly interactive and personalized — CSR with a solid data layer beats over-engineering RSC for gated data.
- **Data layer:** **TanStack Query** for server-state (caching, background refetch, optimistic updates, polling for job status). A **typed API client generated from the backend OpenAPI schema** so frontend and backend types never drift. This is a strong maintainability lever — one source of truth for the contract.
- **State:** server-state in TanStack Query; minimal global UI state in React context or Zustand (auth/session, theme). Avoid a heavyweight global store.
- **Auth on the client:** access token kept in memory; refresh via httpOnly cookie (see §14). Route protection through a layout guard + middleware.
- **Component strategy:** `ui/` = shadcn primitives (unstyled-ish, composable); `features/` = domain composites (e.g., `CandidateRankTable`, `GapRadarChart`, `ReportPanel`). Data-fetching lives in hooks, not components.
- **Async UX:** long jobs (parsing, report generation) show progressive states via polling or SSE with skeletons and toasts — never a spinner that blocks the whole page.
- **Accessibility & theming:** shadcn + Radix give a11y baseline; support light/dark.

---

## 6. Database schema (PostgreSQL)

Relational core for entities + `pgvector` columns for embeddings, colocated. Below is the logical schema (types abbreviated).

**`users`** — recruiters/admins
- `id` (uuid, pk), `email` (unique), `password_hash`, `full_name`, `role` (enum: recruiter, admin), `is_active`, `created_at`, `updated_at`

**`organizations`** *(optional multi-tenant seam)*
- `id`, `name`, `created_at` — every owned row carries `org_id` for tenant isolation even in v1 (cheap to add now, painful later).

**`refresh_tokens`** — rotation & revocation
- `id`, `user_id` (fk), `token_hash`, `expires_at`, `revoked_at`, `user_agent`, `created_at`

**`resumes`**
- `id`, `org_id`, `uploaded_by` (fk users), `original_filename`, `storage_key` (object store), `mime_type`, `file_hash` (dedup), `status` (enum: uploaded, parsing, parsed, failed), `raw_text`, `created_at`, `updated_at`

**`candidates`** — the structured entity extracted from a resume
- `id`, `resume_id` (fk, 1:1), `org_id`, `full_name`, `email`, `phone`, `location`, `years_experience`, `current_title`, `seniority` (enum), `summary`, `structured` (jsonb: education, work history, certs, raw skills), `parse_confidence`, `created_at`

**`skills`** — normalized skill dictionary
- `id`, `canonical_name` (unique), `aliases` (text[]), `category`

**`candidate_skills`** — many-to-many with evidence
- `candidate_id`, `skill_id`, `proficiency` (nullable), `evidence` (text span), `source` (extracted/inferred), pk(`candidate_id`,`skill_id`)

**`jobs`** — job descriptions
- `id`, `org_id`, `created_by`, `title`, `company`, `location`, `employment_type`, `seniority`, `raw_text`, `structured` (jsonb: responsibilities, required vs preferred skills, min experience), `status`, `created_at`

**`job_skills`** — required/preferred skills per job
- `job_id`, `skill_id`, `requirement` (enum: required, preferred), `weight`, pk(`job_id`,`skill_id`)

**`match_runs`** — a ranking execution (auditability + reproducibility)
- `id`, `job_id`, `initiated_by`, `params` (jsonb: weights, model versions), `status`, `created_at`

**`match_results`** — per-candidate ranking output
- `id`, `match_run_id`, `candidate_id`, `score`, `semantic_score`, `lexical_score`, `skill_coverage`, `experience_score`, `rank`, `explanation` (jsonb: feature contributions), unique(`match_run_id`,`candidate_id`)

**`reports`** — generated artifacts (recruiter report, interview questions, gap analysis, resume-optimization suggestions)
- `id`, `type` (enum), `subject_type` (candidate/job/match), `subject_id`, `job_id` (nullable), `content` (jsonb / markdown), `model` (string), `prompt_version`, `token_usage`, `status`, `created_at`

**`audit_log`** — who did what (security + explainability trail)
- `id`, `user_id`, `action`, `entity_type`, `entity_id`, `metadata` (jsonb), `created_at`

**`model_registry`** — §22, one row per model version (embedder/reranker/classifier)
- `id`, `name`, `kind` (enum: embedder, reranker, classifier, generation), `version`, `provider`/`source`, `dimension` (nullable), `params` (jsonb), `checksum`, `status` (enum: active, shadow, deprecated), `metrics` (jsonb: eval snapshot), `registered_at`, unique(`name`,`version`)

**`prompt_registry`** — §26, metadata mirror of the file-based prompt assets
- `id`, `key` (e.g. recruiter_report), `version`, `path`, `checksum`, `input_schema` (jsonb), `output_schema` (jsonb), `status` (active/deprecated), `created_at`, unique(`key`,`version`)

**`candidate_features` / `job_features`** — §23 Feature Store (materialized engineered features)
- `id`, `candidate_id`/`job_id` (fk), `feature_set_version`, `features` (jsonb: named numeric/categorical features), `computed_at`, `source_hash` (invalidation), unique(`candidate_id`,`feature_set_version`)

**`eval_runs`** — §27, one row per evaluation execution
- `id`, `suite` (enum: ranking, prompt, hallucination, regression), `target_ref` (model/prompt version under test), `dataset_version`, `metrics` (jsonb: MRR, NDCG, P@K, R@K, hallucination_rate…), `passed` (bool), `baseline_run_id` (nullable), `created_at`

**`observability_events`** — §28, structured operational telemetry (or exported to a TSDB)
- `id`, `trace_id`, `span`, `event_type` (enum: llm_call, embed, retrieve, worker_task, cache), `provider`/`model` (nullable), `latency_ms`, `tokens_in`, `tokens_out`, `cost_usd`, `cache_hit` (nullable), `status`, `error_code` (nullable), `created_at`
- *Note:* high-volume metrics are emitted to Prometheus/OpenTelemetry first; this table is for durable, queryable per-request cost/usage attribution (billing-grade), not hot-path counters.

**Embeddings** — see §7. Kept in dedicated tables so we can version the embedding model without touching entity tables.

**Indexing notes:** btree on all FKs and status columns; GIN on `structured`/`content` jsonb and on `skills.aliases`; `pg_trgm` GIN on skill names for fuzzy alias matching; HNSW on vector columns.

---

## 7. Vector database design

### Choice: `pgvector` vs dedicated vector DB — trade-off

| Option | Pros | Cons |
|---|---|---|
| **pgvector** (in Postgres) | one datastore, transactional consistency between entity and vector, no extra ops, joins between structured filters and vector search in one query, HNSW support | scales to ~1–10M vectors comfortably, not billions; single-node vector perf ceiling |
| **Qdrant / Weaviate / Milvus** | purpose-built ANN, payload filtering, horizontal scale, higher recall at massive scale | second datastore to run/sync, dual-write consistency problem, ops overhead |
| **Pinecone (managed)** | zero ops, scales | cost, vendor lock-in, data leaves your infra, overkill for portfolio |

**Recommendation: `pgvector` for v1**, and it is genuinely the *right* engineering choice here, not just a convenience — recruiter workloads are naturally filtered (by org, job, location, seniority) and pgvector lets us combine a metadata `WHERE` with vector `ORDER BY` in a single transactional query, avoiding the classic "filter then re-rank" dance of external stores. The `VectorIndex` interface is designed so a Qdrant implementation can be dropped in behind it if we ever cross the scale threshold (documented as a future step in §20).

### Embedding table design

**`resume_embeddings`**
- `id`, `candidate_id` (fk), `chunk_id`, `chunk_type` (enum: full, summary, experience, skills), `content` (text), `embedding` (vector(d)), `model_version`, `created_at`

**`job_embeddings`**
- `id`, `job_id` (fk), `chunk_type`, `content`, `embedding` (vector(d)), `model_version`, `created_at`

**Chunking strategy:** resumes are embedded at **multiple granularities** — one whole-document vector for coarse recall, plus section-level vectors (experience, skills, summary) for precise matching and explainability ("matched on *experience*, not just keyword soup"). Same for JDs (responsibilities vs requirements).

**Index:** **HNSW** (`vector_cosine_ops`) over flat/IVFFlat — HNSW gives better recall/latency at our scale and doesn't require a training/`lists` tuning step. Distance metric: **cosine** (embeddings L2-normalized).

**Model versioning:** every vector carries `model_version`. Changing the embedding model = write new rows under a new version + background reindex, then atomically flip the active version. Never silently mix vector spaces.

---

## 8. ML pipeline

### The generative vs. representational split (the key ML decision)

The brief lists HuggingFace / Sentence Transformers / PyTorch. Those are perfect for **representation** (embeddings, similarity, classification). But recruiter reports, interview-question generation, resume-optimization prose, and natural-language explanations are **generation** tasks. Running a self-hosted instruction-tuned LLM good enough for recruiter-grade prose means serving a large model on a GPU — expensive, slow to iterate, and out of scope for a portfolio deploy.

**Recommendation:**
- **Embeddings / retrieval / ranking features → local Sentence Transformers (PyTorch, HuggingFace).** Runs in the worker, no per-call cost, full control.
- **Generation (reports, questions, optimization, NL explanations) → hosted LLM (Claude) behind an `LLMClient` interface.** Default to the latest capable Claude model (e.g. Opus 4.8 for quality-sensitive synthesis; a faster/cheaper Claude tier for high-volume or structured extraction). The interface keeps us provider-agnostic and swappable to a local model later.

This split is itself the "senior" signal: use the right tool per task, keep costs and latency controlled, and abstract the volatile part.

### Embedding model choice — trade-off

| Model | Dim | Quality | Speed | Note |
|---|---|---|---|---|
| `all-MiniLM-L6-v2` | 384 | good | very fast | great baseline, cheap |
| `BAAI/bge-base-en-v1.5` | 768 | strong | moderate | needs query/passage prompt prefixes |
| `intfloat/e5-base-v2` | 768 | strong | moderate | prefix-based, robust retrieval |
| `bge-large` / `e5-large` | 1024 | best | slow | heavy for CPU-only deploy |

**Recommendation: start with `bge-base-en-v1.5` (768-d)** for retrieval quality, keep `all-MiniLM-L6-v2` behind the same interface as a fast/cheap fallback and for local tests. Decision recorded as an ADR; the `model_version` column makes switching safe.

### Reranking

Bi-encoder retrieval is fast but imprecise. Add an optional **cross-encoder reranker** (e.g. `cross-encoder/ms-marco-MiniLM-L-6-v2`) over the top-K retrieved candidates for higher precision on the final shortlist. Trade-off: cross-encoders are O(K) forward passes — only run on top-K (e.g. 50→re-rank→10), never the whole corpus.

### Skill / entity extraction

- Primary: **LLM-based structured extraction** (Claude with a strict JSON schema / tool-use) for resume and JD parsing — robust to messy formatting, returns typed fields. 
- Secondary/validation: rule + dictionary matching against the `skills` table (with `pg_trgm` fuzzy aliasing) to normalize and to catch/verify what the LLM emits.
- This hybrid gives both recall (LLM) and normalization/consistency (dictionary).

### Model & prompt governance

Governance is now factored into dedicated layers rather than living implicitly in the pipeline:

- **All models** (embedders, rerankers, classifiers, and generation providers) are described in the **Model Registry (§22)** — versions, dimensions, status (active/shadow/deprecated), and last eval metrics. The pipeline resolves models *by name+version through the registry*, never by hardcoded string.
- **All generation** goes through the **Generation Engine (§21)** — a provider-agnostic facade over Claude/OpenAI/Gemini/Ollama/Mock.
- **Prompts** are standalone version-controlled assets in `backend/prompts/` managed by the **Prompt Registry (§26)**; `prompt_version` is recorded on every generated `report`.
- **Engineered features** are persisted in the **Feature Store (§23)** so ranking and future learned models reuse identical feature definitions.
- **Quality** is enforced by the **Evaluation Framework (§27)** as a CI gate: model/prompt changes must not regress ranking or hallucination metrics.
- LLM outputs for structured tasks are **schema-validated** (Pydantic) before persistence; invalid → retry with repair prompt → fail the job cleanly.

---

## 9. Resume processing pipeline

```
upload → store raw → enqueue parse job → (worker):
  1. file type detect (pdf/docx/txt/image)
  2. text extraction:
       - PDF: PyMuPDF (fast, layout-aware)
       - DOCX: python-docx
       - scanned/image PDF: OCR fallback (Tesseract) when text layer is empty
  3. text normalization / cleanup
  4. structured extraction (LLM → JSON schema): identity, work history,
     education, skills, certifications, years_experience
  5. skill normalization against skills dictionary (fuzzy + alias)
  6. persist candidate + candidate_skills (transactional)
  7. chunk + embed (full, summary, experience, skills) → resume_embeddings
  8. status = parsed;  emit event / notify client
  on failure at any step → status=failed, structured error, retriable
```

**Design points:**
- **Idempotency & dedup** via `file_hash` — re-uploading the same file doesn't reparse or duplicate a candidate.
- **PII awareness** — extracted PII (email/phone/location) is stored but flagged; there's a hook to redact for certain views (bias mitigation, §13).
- **Confidence scoring** — parser emits `parse_confidence`; low-confidence resumes are surfaced for human review rather than silently trusted.
- Each stage is a pure function over its input → easy to unit test with fixture resumes; the worker just sequences them.

---

## 10. Job description processing pipeline

Structurally parallel to resumes, but the extraction target differs:

```
create/upload JD → enqueue → (worker):
  1. text extraction / normalization
  2. structured extraction (LLM → schema):
       title, seniority, employment_type, min_experience,
       responsibilities[], required_skills[], preferred_skills[]
  3. skill normalization + weight assignment (required > preferred)
  4. persist job + job_skills
  5. chunk + embed (full, responsibilities, requirements) → job_embeddings
  6. status = ready
```

Requirements are split into **required vs preferred** with weights, because ranking (§11) treats a missing *required* skill very differently from a missing *preferred* one — this distinction is what makes gap analysis meaningful.

---

## 11. Candidate ranking pipeline

Ranking is **hybrid and explainable**, not a single cosine score. Given a `job` and a candidate pool:

```
1. Candidate recall (fast, wide):
     - vector search job_embedding ↔ resume_embeddings (pgvector HNSW),
       filtered by org / hard constraints (location, work auth if present)
     - lexical/keyword recall (Postgres full-text / BM25-style) in parallel
     - union → candidate set

2. Feature computation per candidate:
     - semantic_score      (cosine, best-matching chunks)
     - lexical_score       (keyword overlap on required terms)
     - skill_coverage      (required skills matched / total, weighted)
     - experience_score    (years & seniority fit vs requirement)
     - recency/other structured signals

3. (optional) cross-encoder rerank of top-K for precision

4. Score fusion:
     final = w1·semantic + w2·skill_coverage + w3·experience
             + w4·lexical   (+ reranker signal)
     weights configurable per match_run (stored in params)

5. Explanation generation:
     - per-feature contribution to final score (transparent weighted terms)
     - matched vs missing required/preferred skills
     - evidence spans from the resume
     store in match_results.explanation (jsonb)

6. Persist match_run + match_results (ranked); return page 1 to client
```

**Why hybrid over pure embeddings:** pure semantic similarity rewards "sounds similar" and can miss hard requirements (specific certification, minimum years). Combining semantic recall with **explicit, auditable structured features** yields rankings a recruiter can trust *and defend* — and it's the foundation for explainability (§below) and gap analysis. The weights being stored per `match_run` makes runs reproducible and A/B-able.

**Explainability approach:** because the final score is a **transparent linear fusion of named features**, each candidate's explanation is a direct, faithful attribution (no post-hoc SHAP approximation needed for the fusion layer). The one opaque component (embedding similarity) is explained by surfacing the **top matching text chunks** and the specific skills matched. This "glass-box fusion over black-box features" pattern is deliberately chosen over an end-to-end learned ranker precisely because explainability is a first-class product requirement here.

---

## 12. LLM interaction flow

All generation flows through the **Generation Engine (§21)** — a provider-agnostic facade — invoked from workers. Prompts come from the **Prompt Registry (§26)**, context from the **RAG pipeline (§24)**, and every call is metered by **Observability (§28)**:

```
service builds request →
  GenerationEngine.generate(task, context, output_schema):
    1. resolve prompt template by (key, version) from Prompt Registry (§26)
       inject structured context built by the Context Builder (§24)
       (parsed candidate/job data — NOT raw untrusted blobs verbatim
        into the instruction channel; see §13 prompt-injection)
    2. attach output schema (tool-use / JSON mode) for structured tasks
    3. dispatch to the configured GenerationProvider
       (Claude | OpenAI | Gemini | Ollama | Mock), timeout + retry/backoff
    4. validate output against Pydantic schema
       - valid   → return
       - invalid → single repair attempt → else fail job
    5. emit observability event: provider, model, prompt_version,
       tokens_in/out, cost_usd, latency_ms (§28)
    6. record model, prompt_version, token_usage on the report row
```

The provider is selected by configuration/policy (per task, per environment) — e.g. `Mock` in tests, `Ollama` for local/offline dev, `Claude` in production — with **no change to calling code**. See §21 for the abstraction contract.

**Feature → prompt mapping:**
- **Recruiter report** — synthesize candidate strengths/risks vs a job from *structured* match data.
- **Skill-gap analysis** — LLM narrates the already-computed gap (missing required/preferred skills) into actionable prose + learning suggestions. The *facts* come from §11, not from the LLM freelancing.
- **Resume optimization** — suggestions to better match a target JD, grounded in the gap.
- **Interview questions** — generated from matched skills + identified gaps, tagged by competency/difficulty.
- **Candidate comparison** — structured side-by-side synthesized from two candidates' match results.

**Grounding principle:** LLMs *narrate and synthesize* facts the deterministic pipeline computed; they do **not** invent scores or rankings. This keeps outputs consistent with the numbers shown in the UI and reduces hallucination risk. Every generative feature is backed by structured data first.

**Cost/latency controls:** cache reports keyed by (subject, job, model, prompt_version); regenerate only on demand or when inputs change. Stream long generations to the client via SSE.

---

## 13. Security architecture

- **Transport:** HTTPS everywhere; HSTS at the edge.
- **AuthN:** JWT access tokens (short-lived) + refresh tokens with rotation & revocation (§14). Passwords hashed with **argon2** (or bcrypt).
- **AuthZ:** role-based (recruiter/admin) + **row-level ownership/tenant checks** on every query (`org_id`/`uploaded_by`). Enforced in the repository/service layer, never trust a client-supplied id.
- **Input validation:** Pydantic on every request boundary; strict file-type and size limits on uploads; reject/scan unexpected mime types.
- **File handling:** raw files in object storage with random keys, not web-served directly; served via short-lived signed URLs. Never execute uploaded content.
- **Secrets:** via env/secret manager, never in code or images; `.env` git-ignored; separate secrets per environment.
- **Prompt injection defense:** resume/JD text is **untrusted data**. It is passed to the LLM in a clearly delimited *data* section with instructions that it is content-to-analyze, never as executable instructions; structured extraction uses schema-constrained output; we never let resume text alter tool selection or system directives. (Directly relevant given the platform's whole input surface is user-uploaded documents.)
- **PII & fairness:** PII is minimized in prompts where not needed; provide a bias-mitigation mode that redacts name/gender/age-correlated fields before ranking/reporting. Log access to PII in `audit_log`.
- **Rate limiting & abuse:** per-user/IP rate limits at the edge and on expensive endpoints (search, generate).
- **Auditability:** `audit_log` records security-relevant actions.
- **Dependency hygiene:** pinned deps, automated vuln scanning in CI (pip-audit / npm audit / Trivy on images).
- **OWASP Top 10** checklist as a CI gate item; CORS locked to known frontend origins.

---

## 14. Authentication flow

**Recommended: JWT access token (in-memory) + rotating refresh token (httpOnly, Secure, SameSite cookie).**

### Trade-off

| Approach | Pros | Cons |
|---|---|---|
| Access token in localStorage | simple | XSS can steal it |
| **Access in memory + refresh in httpOnly cookie** | refresh token not JS-readable (XSS-resistant); access token short-lived | needs CSRF care on the refresh endpoint (mitigated by SameSite + custom header) |
| Session cookies (server sessions) | easy revoke | stateful, less "API-first", scaling nuance |

**Recommendation: the middle option.** Access token (~15 min) held in memory and sent as `Authorization: Bearer`; refresh token (~7 days) in an httpOnly Secure SameSite=strict cookie, **rotated on every use** with reuse-detection (a replayed old refresh token → revoke the whole family). Refresh tokens are stored hashed in `refresh_tokens` for server-side revocation.

```
Register → hash password (argon2) → create user
Login    → verify → issue access (JWT) + refresh (rotated, stored hashed as cookie)
Request  → Bearer access token → verify sig/exp/claims → load current_user (deps)
Expiry   → 401 → client calls /auth/refresh (cookie) → new access + rotated refresh
Logout   → revoke refresh family + clear cookie
Reuse of old refresh token → detect → revoke family → force re-login (theft response)
```

Access-token claims: `sub` (user id), `role`, `org_id`, `exp`, `iat`, `jti`. AuthZ decisions read from claims but ownership is re-checked at the data layer.

---

## 15. API design philosophy

- **REST, resource-oriented, versioned** under `/api/v1`. Clear plural nouns, HTTP verbs carry semantics, correct status codes.
- **Contract-first via OpenAPI** — FastAPI auto-generates the schema; the frontend client and TS types are **generated from it**, eliminating drift. This is a deliberate maintainability investment.
- **Async-by-default for heavy work:** long operations return `202` + a job resource (`/jobs/{id}` style status), not a blocked connection. Consistent job envelope: `{ id, status, progress, result_url, error }`.
- **Consistent envelopes & errors:** success payloads are the resource; errors use RFC 9457 `problem+json` with a stable `type`, `title`, `detail`, `code`.
- **Pagination, filtering, sorting** standardized (cursor or limit/offset) on all list endpoints.
- **Idempotency** for create-by-upload via file hash; optional `Idempotency-Key` header on generation endpoints.
- **No leaky abstractions:** internal model versions/scoring internals exposed only where they serve the product (explanations), not accidentally.
- **Statelessness:** the API tier holds no session state → horizontally scalable behind the edge.

REST is recommended over GraphQL for v1: the access patterns are well-known and resource-shaped, OpenAPI code-gen is excellent, and GraphQL's flexibility isn't worth its caching/complexity cost here. gRPC is unnecessary (browser client, no perf-critical internal mesh yet).

---

## 16. REST endpoints (v1)

**Auth**
- `POST /api/v1/auth/register`
- `POST /api/v1/auth/login`
- `POST /api/v1/auth/refresh`
- `POST /api/v1/auth/logout`
- `GET  /api/v1/auth/me`

**Resumes / candidates**
- `POST /api/v1/resumes` — upload (multipart) → `202` + job
- `GET  /api/v1/resumes/{id}` — raw/parse status
- `GET  /api/v1/candidates` — list (filter: skill, seniority, location; paginated)
- `GET  /api/v1/candidates/{id}` — structured profile
- `DELETE /api/v1/candidates/{id}`

**Jobs (JDs)**
- `POST /api/v1/jobs` — create/upload JD → `202` + job
- `GET  /api/v1/jobs` — list
- `GET  /api/v1/jobs/{id}`
- `PATCH /api/v1/jobs/{id}`
- `DELETE /api/v1/jobs/{id}`

**Search & ranking**
- `POST /api/v1/search` — semantic/hybrid candidate search (query or job-based)
- `POST /api/v1/jobs/{id}/rank` — run ranking → `202` + match_run
- `GET  /api/v1/match-runs/{id}` — run status
- `GET  /api/v1/match-runs/{id}/results` — ranked candidates (paginated, with explanations)

**AI features (generation)**
- `POST /api/v1/reports` — `{ type, subject_id, job_id? }` → `202` + report job
- `GET  /api/v1/reports/{id}`
- `POST /api/v1/candidates/{id}/gap-analysis` (against a job)
- `POST /api/v1/candidates/{id}/interview-questions` (against a job)
- `POST /api/v1/candidates/{id}/resume-optimization` (against a job)
- `POST /api/v1/compare` — `{ candidate_ids[], job_id }` → comparison

**AI Hiring Copilot (§25)**
- `POST /api/v1/copilot/ask` — `{ question, job_id?, filters? }` → grounded NL answer + cited candidates (SSE-streamable)
- `POST /api/v1/copilot/conversations` — start a conversation (multi-turn context)
- `GET  /api/v1/copilot/conversations/{id}` — history + citations

**Jobs/async**
- `GET  /api/v1/tasks/{id}` — generic async job status (or SSE `/tasks/{id}/stream`)

**Admin / ML ops (admin role)**
- `GET  /api/v1/admin/models` — Model Registry (§22) listing; `PATCH /admin/models/{id}` to set status (active/shadow/deprecated)
- `GET  /api/v1/admin/prompts` — Prompt Registry (§26) versions
- `POST /api/v1/admin/evals` — trigger an evaluation suite (§27) → `202` + eval_run
- `GET  /api/v1/admin/evals/{id}` — eval results vs baseline

**Ops**
- `GET  /health` (liveness), `GET /ready` (readiness), `GET /metrics` (Prometheus, §28)

All resource endpoints enforce org/ownership scoping server-side.

---

## 17. Data models (domain, not ORM)

Conceptual domain objects (Pydantic DTOs at the boundary; ORM models in `models/`):

- **User** { id, email, full_name, role, org_id, is_active }
- **Candidate** { id, name, contact(PII), location, years_experience, current_title, seniority, summary, skills: [SkillRef], work_history: [Experience], education: [Education], certifications, parse_confidence, resume_ref }
  - **Experience** { title, company, start, end, description, skills[] }
  - **Education** { degree, institution, field, year }
  - **SkillRef** { canonical_name, proficiency?, evidence?, source }
- **Job** { id, title, company, location, seniority, employment_type, min_experience, responsibilities[], required_skills: [SkillReq], preferred_skills: [SkillReq] }
  - **SkillReq** { canonical_name, weight, requirement }
- **MatchRun** { id, job_id, params(weights, model_versions), status, created_at }
- **MatchResult** { candidate_id, rank, score, semantic_score, lexical_score, skill_coverage, experience_score, explanation: { feature_contributions, matched_skills, missing_required, missing_preferred, evidence_chunks } }
- **Report** { id, type, subject_ref, job_ref?, content, model, prompt_version, token_usage, status }
- **EmbeddingRecord** { owner_ref, chunk_type, content, vector, model_version }

The **explanation object is a first-class model**, not an afterthought — explainability is a product feature, so it's a typed, persisted structure.

---

## 18. Recommended project milestones

Sequenced to always have a demoable vertical slice (portfolio-friendly), risk front-loaded.

- **M0 — Foundations (walking skeleton).** Repo, Docker Compose (Postgres+pgvector, Redis, MinIO), FastAPI app factory, Next.js shell, CI (lint/test/build), health endpoints, one trivial end-to-end request. *Exit: everything boots with one command.*
- **M1 — Auth & tenancy.** Register/login/refresh/logout, JWT + rotation, RBAC + org scoping, protected dashboard shell. *Exit: a user can log in and see an empty dashboard.*
- **M2 — Ingestion & parsing.** Upload → object store → worker parse pipeline (PDF/DOCX/OCR) → structured candidate + skills. Job-status UX. *Exit: upload a resume, see a parsed candidate profile.*
- **M3 — Embeddings & search.** Embedder abstraction, resume/JD embedding, pgvector HNSW, semantic + hybrid search endpoint and UI. *Exit: search candidates semantically.*
- **M4 — Ranking & explainability.** JD ingestion, hybrid ranking pipeline, match_runs/results, explanation objects, ranked table UI with per-candidate breakdown. *Exit: rank candidates for a job with visible reasons.*
- **M5 — AI features.** LLMClient abstraction + versioned prompts: recruiter reports, gap analysis, interview questions, resume optimization, comparison. Report caching + SSE streaming. *Exit: generate a recruiter report.*
- **M6 — Hardening & delivery.** Test coverage to target, monitoring (Prometheus/Grafana + structured logs + Sentry), rate limiting, security pass (OWASP, prompt-injection, PII/bias mode), performance tuning, docs/ADRs, deploy pipeline. *Exit: production-grade, documented, monitored.*

Testing (pytest + integration + frontend) and CI gates are built **incrementally from M0**, not bolted on at M6.

---

## 19. Risks and mitigation

| Risk | Impact | Mitigation |
|---|---|---|
| **Parsing quality on messy/scanned resumes** | garbage-in → bad everything | multi-extractor + OCR fallback, `parse_confidence`, human-review queue, LLM extraction with schema validation |
| **LLM hallucination in reports** | untrustworthy output, reputational | ground generation in computed structured facts; LLM narrates, never invents scores; schema-validate structured outputs |
| **Prompt injection via uploaded documents** | data exfil / manipulated output | treat all document text as untrusted data channel, delimited; schema-constrained outputs; no tool/instruction control from content (§13) |
| **Bias / fairness / legal exposure in ranking** | discriminatory outcomes, compliance risk | explainable glass-box fusion, optional PII-redaction mode, audit log, documented scoring, human-in-the-loop framing (assist not auto-decide) |
| **Embedding model drift / re-index cost** | inconsistent search after model change | `model_version` on every vector, background reindex + atomic version flip, never mix spaces |
| **pgvector scale ceiling** | latency at large corpora | HNSW tuning + metadata pre-filtering now; `VectorIndex` interface ready for Qdrant swap (§20) |
| **LLM cost/latency** | slow UX, runaway spend | report caching, streaming, cheaper Claude tier for high-volume/structured tasks, budget alerts on token usage |
| **Heavy jobs blocking API** | timeouts, poor UX | strict worker/API separation, async job envelope, no heavy ML in event loop |
| **Scope creep (many features)** | never ships | milestone vertical slices, each independently demoable; features behind the same abstractions |
| **Secret/PII leakage** | breach | secret manager, signed URLs, PII minimization in prompts, audit logging, dependency scanning |
| **Frontend/backend contract drift** | integration bugs | OpenAPI-generated client & types, single source of truth |

---

## 20. Future scalability considerations

- **Vector scale-out:** swap the `VectorIndex` implementation from pgvector to **Qdrant/Milvus** when corpus/latency demands, keeping the interface. Dual-write + backfill migration path already implied by `model_version` design.
- **Service extraction:** the parser, embedder, and generation workers are already process-isolated; promoting any to a standalone service is a deployment change, not a rewrite (clean module boundaries were built for this).
- **GPU serving / self-hosted LLM:** if cost or data-residency requires, introduce a dedicated inference service (vLLM/TGI) behind the existing `LLMClient` and `Embedder` interfaces.
- **Horizontal scaling:** API tier is stateless → scale replicas behind the edge; worker pool scales independently by queue depth (autoscaling on Redis backlog).
- **Caching tiers:** Redis for search/report caches now; add CDN for static frontend and signed-URL assets.
- **Multi-tenancy hardening:** `org_id` seam already present → can evolve to Postgres RLS (row-level security) or schema-per-tenant for enterprise.
- **Event-driven evolution:** replace direct enqueue with a broker (e.g. Kafka/NATS) if we need fan-out, streaming ingestion, or analytics pipelines.
- **Feature store / learned ranker:** once labeled recruiter feedback accumulates, evolve the fusion weights → a learned LTR model, with the explainability layer preserved via feature attribution.
- **Observability maturity:** from metrics/logs to distributed tracing (OpenTelemetry) across API→worker→LLM, plus ML-quality monitoring (retrieval recall, parse-confidence trends, report acceptance rates).
- **Deployment beyond Compose:** the Compose topology maps cleanly to Kubernetes (Deployments for API/workers, StatefulSet/managed Postgres, HPA on workers) when scale warrants.

---

## 21. Generation Engine (provider-agnostic LLM layer)

Revision 0.2 replaces the single `LLMClient` with a **Generation Engine**: a facade over a `GenerationProvider` protocol with interchangeable implementations. No calling code ever names a vendor.

### Contract

```
GenerationProvider (protocol)
  ├─ generate(messages, output_schema?, params) -> GenerationResult
  ├─ stream(messages, params) -> AsyncIterator[chunk]
  └─ capabilities -> { supports_tools, supports_json, max_context, modality }

GenerationResult
  { text | structured, model, tokens_in, tokens_out, cost_usd,
    finish_reason, provider_meta }
```

### Providers (pluggable)

| Provider | Impl target | Primary use |
|---|---|---|
| **Claude** | Anthropic API (default: latest Opus/Sonnet tier per task) | production synthesis, highest quality |
| **OpenAI** | GPT models | portability / fallback / comparison |
| **Gemini** | Google models | portability / multimodal option |
| **Ollama** | local models (Llama/Qwen/…) | offline & privacy-sensitive dev, zero-cost local runs |
| **Mock** | deterministic canned outputs | unit tests, CI, eval fixtures — **no network, no cost** |

### Selection & resilience

- **Selection policy** is configuration, not code: a `GENERATION_PROVIDER` setting plus optional per-task overrides (e.g. cheap tier for high-volume extraction, top tier for reports). The engine resolves provider + model through the **Model Registry (§22)**.
- **Capability negotiation:** the engine checks `capabilities` before requesting tool-use/JSON mode and degrades gracefully (e.g. JSON-mode → prompted JSON + parse) when a provider lacks a feature.
- **Resilience:** timeout, retry with backoff, and an optional **fallback chain** (primary provider → secondary) so a provider outage degrades rather than fails.
- **Normalization:** each provider adapter normalizes token accounting and cost into the common `GenerationResult`, which feeds Observability (§28) uniformly regardless of vendor.

**Why a facade over direct SDK calls:** it makes the most volatile, most expensive dependency swappable, testable (Mock), and cost-observable in one place — the core reason to abstract it rather than sprinkle vendor SDK calls across services.

---

## 22. Model Registry

A single source of truth for every model the platform uses — embedders, rerankers, classifiers, and generation models — decoupling model *identity* from model *usage*.

### Responsibilities

- **Catalog:** name, kind, version, source/provider, dimension (for embedders), params, checksum. Persisted in `model_registry` (§6).
- **Resolution:** code asks the registry for `active` model of a kind (e.g. "active embedder"); it returns a loaded, cached handle. No hardcoded model strings anywhere else.
- **Lifecycle / status:** `active`, `shadow` (runs in parallel for comparison without serving users), `deprecated`. Enables safe rollout: register new version → run in shadow → evaluate (§27) → flip to active → deprecate old.
- **Version metadata:** attaches the latest eval snapshot (§27) so "which model is live and how good is it" is answerable from one place.
- **Loading strategy:** lazy-load + LRU cache in the worker; embedders/rerankers are memory-heavy, so the registry owns their lifecycle (load, warm, evict) rather than leaking that into services.

### Interaction with embeddings

The `model_version` stamped on every vector (§7) is a **registry key**. A model swap = register new version → background reindex under the new key → atomically flip active → deprecate old. The registry makes this a governed, auditable operation instead of an ad-hoc code change.

---

## 23. Feature Store

Ranking (§11) computes engineered features (skill coverage, experience fit, recency, semantic sub-scores, …). Revision 0.2 **persists** these in a Feature Store so they are computed once and reused — by ranking, by the Copilot, and by any future learned ranker.

### Design

- **Tables:** `candidate_features` and `job_features` (§6) hold versioned, named feature vectors as jsonb, keyed by entity + `feature_set_version`.
- **Materialization:** features are computed by feature extractors (in `ml/features/`) during ingestion (§9/§10) and refreshed when source data or the feature-set definition changes (`source_hash` invalidation).
- **Reuse:** ranking reads features instead of recomputing per match_run → faster, deterministic, and reproducible (a match_run records which `feature_set_version` it used).
- **Point-in-time correctness:** because features are versioned and stamped with `computed_at`, a past match_run can be explained/reproduced with the exact features it saw — critical for auditability and fairness defensibility.

### Trade-off (why now, not later)

| Option | Pros | Cons |
|---|---|---|
| Compute features inline every ranking | simple, always fresh | repeated cost, non-reproducible, no reuse across features |
| **Materialized Feature Store (recommended)** | reuse, reproducibility, foundation for learned ranking (LTR) | invalidation logic, small storage cost |

A dedicated feature-store product (Feast, etc.) is **out of scope** — a Postgres-backed jsonb table is the right weight for this scale, behind a `FeatureStore` interface that could later front Feast if needed.

---

## 24. Retrieval-Augmented Generation (RAG) pipeline

Every generative feature (reports, gap analysis, interview questions, resume optimization, and especially the Copilot §25) is **grounded** through an explicit RAG pipeline. This makes concrete the §12 principle "LLMs narrate facts, they don't invent them."

### Pipeline

```
Document ──▶ Chunk ──▶ Embed ──▶ Retrieve ──▶ Context Builder ──▶ Prompt ──▶ LLM ──▶ Structured Output
```

1. **Document** — a resume, JD, or the corpus of candidates for a job.
2. **Chunk** — multi-granularity chunking (full / summary / experience / skills for resumes; responsibilities / requirements for JDs), per §7. Chunk size tuned to the embedder's context and to keep sections semantically coherent.
3. **Embed** — via the active embedder resolved from the Model Registry (§22); vectors stored with `model_version` (§7).
4. **Retrieve** — pgvector HNSW similarity **plus metadata pre-filtering** (org, job, location, seniority) plus optional lexical recall; then optional **cross-encoder rerank** of top-K (§8).
5. **Context Builder** — assembles retrieved chunks + **structured facts from the Feature Store (§23)** + match results (§11) into a token-budgeted, clearly delimited context block. Deduplicates, orders by relevance, truncates to budget, and tags each piece with its source id for **citations**.
6. **Prompt** — a versioned template from the Prompt Registry (§26) with the context injected into a delimited *data* channel (never the instruction channel — §13 prompt-injection defense).
7. **LLM** — the Generation Engine (§21) with the configured provider.
8. **Structured Output** — schema-validated (Pydantic), with **source citations** carried through so the UI can show *which candidate/section* grounded each statement.

**Key property:** because retrieval is filtered and citations are preserved end-to-end, generated answers are attributable and auditable — the anti-hallucination backbone (evaluated in §27).

---

## 25. AI Hiring Copilot

A conversational surface letting recruiters **ask natural-language questions about candidates** instead of only reading dashboards — e.g. *"Which of my shortlisted candidates have production Kubernetes experience and are open to remote?"* or *"Compare the top 3 for the backend role on system-design depth."*

### How it works (RAG over the candidate corpus)

```
recruiter question
  → intent/entities (optional light parse: role, filters, comparison?)
  → Retrieve (§24): semantic search over resume_embeddings,
       scoped to the recruiter's org + any named job/filters
  → Context Builder: retrieved chunks + Feature Store facts (§23)
       + existing match_results (§11) if a job is in context
  → Prompt (copilot_answer template, §26)
  → Generation Engine (§21)
  → grounded answer + candidate citations (clickable → profile)
```

### Design points

- **Grounded & cited, not free-associating:** answers cite specific candidates/sections (§24). If retrieval returns nothing relevant, the Copilot says so rather than fabricating — a hallucination-guarded behavior tested in §27.
- **Scoped & permissioned:** retrieval is always constrained to the caller's `org_id`/ownership (§13). The Copilot can never surface candidates the user can't access.
- **Multi-turn:** conversations persist context (prior question, job focus, referenced candidates) so follow-ups work naturally.
- **Prompt-injection aware:** candidate text is untrusted data in a delimited channel; a resume cannot instruct the Copilot (§13).
- **Reuses existing machinery:** no new retrieval/generation stack — it is the RAG pipeline (§24) + Generation Engine (§21) + Feature Store (§23) composed behind a chat endpoint (§16). This is why the earlier abstractions were built.

### UX

A chat panel alongside the dashboard; answers render with inline candidate chips linking to profiles, streamed via SSE. Positioned as **decision support** (assist, cite, let the recruiter verify), consistent with the fairness/human-in-the-loop stance in §13/§19.

---

## 26. Prompt versioning & management

Prompts are treated as **version-controlled assets**, not inline strings buried in code.

- **Storage:** structured files under `backend/prompts/<key>/vN.yaml` (template + metadata: input variables, expected output schema, model hints, description, changelog). Version-controlled in git → full history, diff, review.
- **Prompt Registry:** loads and validates these assets at boot, mirrors metadata into `prompt_registry` (§6), and serves them by `(key, version)`. The Generation Engine (§21) requests prompts through it.
- **Binding to outputs:** every generated `report` records the exact `prompt_version` used → reproducibility and A/B analysis.
- **Lifecycle:** multiple versions coexist (`active`/`deprecated`); a new prompt version can run in shadow and be scored by the Evaluation Framework (§27) before promotion.
- **Why assets over inline strings:** enables review/diffing, non-code iteration, deterministic tests, safe rollout, and eval-gated promotion — impossible with strings scattered through services.

---

## 27. Evaluation Framework

A first-class, CI-integrated framework that answers "did this model/prompt change make things better or worse?" — the guardrail that keeps ML changes from silently regressing quality.

### Suites

1. **Ranking metrics** over labeled/golden query→candidate sets:
   - **MRR** (Mean Reciprocal Rank), **NDCG@K**, **Precision@K**, **Recall@K**.
   - Run against `datasets/ranking/golden_labels.jsonl`; results stored in `eval_runs` (§6) and compared to a baseline run.
2. **Prompt evaluation** — scores generation quality on curated cases (rubric/LLM-as-judge + structural checks: does output satisfy schema, cover required fields, respect length/format).
3. **Hallucination evaluation** — verifies generated claims are **grounded in the provided context** (§24): every asserted fact must trace to a retrieved/structured source; ungrounded claims count against a `hallucination_rate`. Especially gates the Copilot (§25) and reports.
4. **Regression tests** — assert that key metrics do not drop below thresholds vs. the stored baseline; wired into CI as a gate on model/prompt/pipeline changes.
5. **Benchmark datasets** — versioned fixtures under `datasets/` (golden ranking labels, prompt eval cases, hallucination probes). Versioned so eval results are comparable over time.

### Operating model

- Evaluations run **offline** (CI + on-demand via `POST /admin/evals`, §16), not in the request path.
- The **Mock provider (§21)** and deterministic fixtures make prompt/regression tests reproducible and free.
- Results feed the **Model Registry (§22)** metadata (so "active model" carries its scorecard) and are surfaced in the admin UI.
- **Shadow → evaluate → promote** is the standard rollout for any model or prompt change.

**Why it matters:** without this, ML quality is vibes. With it, every model swap, prompt edit, or embedder upgrade is a measured, reversible decision — the difference between a demo and a production ML system.

---

## 28. Observability layer

Cross-cutting instrumentation so the system is measurable in production. Emitted uniformly from the API, workers, Generation Engine, and ML layers; exported to Prometheus/Grafana + OpenTelemetry traces + structured logs, with durable per-request cost/usage in `observability_events` (§6).

### Tracked signals

| Signal | Where | Why |
|---|---|---|
| **Latency** (p50/p95/p99) | every endpoint + stage | UX SLOs, regression detection |
| **Token usage** (in/out) | Generation Engine (§21), per provider/model/task | cost attribution, budget alerts |
| **API cost (USD)** | Generation Engine, normalized per provider | spend tracking, per-feature cost |
| **Embedding latency** | Embedder / worker | pipeline bottleneck detection |
| **Cache hit ratio** | Redis caches (search, reports, features) | efficiency, cost avoidance |
| **Worker execution time** | arq tasks, per task type | queue health, autoscaling signal |
| **Failures / error rates** | all layers, by `error_code` | reliability, alerting |

### Design points

- **Correlation:** a `trace_id` is created at the API edge and propagated into worker jobs and Generation Engine calls, so a single recruiter action (upload → parse → embed → rank → report) is traceable end-to-end across process boundaries.
- **Uniform cost/token accounting:** because all generation flows through the Engine (§21), token/cost capture is provider-agnostic and lives in one place — no per-vendor bespoke metering.
- **Two-tier storage:** hot counters/histograms → Prometheus (dashboards, alerts); durable per-request attribution → `observability_events` (billing-grade queries like "cost per report type this month").
- **Alerting:** budget thresholds (daily token spend), error-rate spikes, queue backlog, p95 latency breaches.
- **ML-quality observability** (retrieval recall, parse-confidence trends, report acceptance) links to the Evaluation Framework (§27) for online↔offline consistency.

---

## Appendix A — Confirmed vs. adjusted stack decisions

| Area | Brief | Decision | Rationale |
|---|---|---|---|
| Backend | FastAPI/Python | ✅ confirmed, modular monolith + async workers | right scale, clean boundaries |
| DB | PostgreSQL | ✅ confirmed | relational core + pgvector colocated |
| Vectors | pgvector (unless better) | ✅ pgvector for v1 | transactional filtered ANN; swap path kept |
| Embeddings | HF / Sentence-Transformers / PyTorch | ✅ local, `bge-base-en-v1.5` default | quality/cost/control |
| Generation | (implied) | ➕ **Generation Engine** (§21): Claude/OpenAI/Gemini/Ollama/Mock providers | fully provider-agnostic; testable, cost-observable, swappable |
| Model mgmt | (unspecified) | ➕ **Model Registry** (§22) | one source of truth; governed model rollout |
| Features | (inline in ranking) | ➕ **Feature Store** (§23) | reuse, reproducibility, LTR foundation |
| Grounding | (implicit) | ➕ explicit **RAG pipeline** (§24) | attributable, cited, anti-hallucination |
| Copilot | (not in brief) | ➕ **AI Hiring Copilot** (§25) | NL Q&A over candidates via retrieval |
| Prompts | inline strings | ➕ **Prompt Registry** (§26), file assets | reviewable, versioned, eval-gated |
| Quality | (unspecified) | ➕ **Evaluation Framework** (§27) | MRR/NDCG/P@K/R@K + hallucination + regression gates |
| Ops visibility | (basic monitoring) | ➕ **Observability layer** (§28) | latency/token/cost/cache/worker/failure telemetry |
| Job queue | (unspecified) | ➕ **arq** (Celery fallback) | async-native, Redis-backed |
| Auth | JWT | ✅ JWT access + rotating refresh (httpOnly) | XSS/theft resistant |
| API style | REST | ✅ REST + OpenAPI-generated client | contract-first, no drift |
| Frontend data | (unspecified) | ➕ TanStack Query + generated client | server-state + type safety |
| Deploy | Docker Compose | ✅ confirmed, K8s-ready topology | portfolio-appropriate, scalable path |

The material additions beyond the brief are the **provider-agnostic Generation Engine**, **Model Registry**, **Feature Store**, **RAG pipeline**, **AI Hiring Copilot**, **Prompt Registry**, **Evaluation Framework**, **Observability layer**, and the **async worker tier** — all load-bearing for production ML readiness, and each justified in its section. None of these changes the modular-monolith foundation; they slot into the existing layered architecture as new modules behind interfaces.

---

## Appendix B — Revision 0.2 milestone impact

The new capabilities map onto the existing milestones (§18) rather than adding a separate track:

| Capability | Milestone | Note |
|---|---|---|
| Generation Engine (§21) + Prompt Registry (§26) | **M5** (was: LLMClient) | providers + prompt assets from the start of generative work |
| Model Registry (§22) | **M3** | introduced with embeddings; every model registered from first use |
| Feature Store (§23) | **M4** | features materialized when ranking is built |
| RAG pipeline (§24) | **M4→M5** | retrieval formalized at ranking, reused for generation |
| AI Hiring Copilot (§25) | **M5** | composes RAG + Generation Engine; ships with AI features |
| Evaluation Framework (§27) | **M3 onward** | ranking metrics at M4, prompt/hallucination at M5, regression gates in CI throughout |
| Observability (§28) | **M0 onward** | trace-id + basic metrics from the walking skeleton; cost/token metering lands with M5 |

Guiding principle unchanged: each milestone remains an independently demoable vertical slice, and every new layer sits behind an interface so it is testable (Mock provider, fake registry) without external dependencies.
