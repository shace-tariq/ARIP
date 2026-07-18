-- =====================================================================
-- Postgres initialisation — runs once on first container start.
-- M0: enable the pgvector extension only. No domain tables are created
-- here; schema management is owned by Alembic migrations (added later).
-- =====================================================================

CREATE EXTENSION IF NOT EXISTS vector;
