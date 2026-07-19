"""semantic_search_embeddings

Revision ID: 7a3f9c21b6de
Revises: d59c71842e29
Create Date: 2026-07-19 18:00:00.000000

Adds `jobs`, `job_embeddings`, `resume_embeddings` with native pgvector
columns + HNSW indexes (§3 Semantic Search). This migration targets
PostgreSQL only — hermetic tests build schema via `Base.metadata.create_all`
against SQLite, where `EmbeddingVector` (app/db/types.py) falls back to a
JSON column instead, so no dialect branching is needed here.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

revision: str = "7a3f9c21b6de"
down_revision: str | None = "d59c71842e29"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_EMBEDDING_DIM = 384  # must match Settings.embedding_dimension (all-MiniLM-L6-v2)


def upgrade() -> None:
    # Defensive: init.sql enables this on first container start; re-assert
    # here in case a migration runs against a pre-existing volume/database.
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "jobs",
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("raw_text", sa.Text(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["org_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_jobs_org_id"), "jobs", ["org_id"], unique=False)

    op.create_table(
        "job_embeddings",
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("chunk_type", sa.String(length=32), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("embedding", Vector(_EMBEDDING_DIM), nullable=False),
        sa.Column("model_version", sa.String(length=100), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_job_embeddings_job_id"), "job_embeddings", ["job_id"], unique=False)
    op.create_index(
        "ix_job_embeddings_embedding_hnsw",
        "job_embeddings",
        ["embedding"],
        unique=False,
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )

    op.create_table(
        "resume_embeddings",
        sa.Column("candidate_id", sa.Uuid(), nullable=False),
        sa.Column("chunk_type", sa.String(length=32), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("embedding", Vector(_EMBEDDING_DIM), nullable=False),
        sa.Column("model_version", sa.String(length=100), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["candidate_id"], ["candidates.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_resume_embeddings_candidate_id"),
        "resume_embeddings",
        ["candidate_id"],
        unique=False,
    )
    op.create_index(
        "ix_resume_embeddings_embedding_hnsw",
        "resume_embeddings",
        ["embedding"],
        unique=False,
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )


def downgrade() -> None:
    op.drop_index("ix_resume_embeddings_embedding_hnsw", table_name="resume_embeddings")
    op.drop_index(op.f("ix_resume_embeddings_candidate_id"), table_name="resume_embeddings")
    op.drop_table("resume_embeddings")

    op.drop_index("ix_job_embeddings_embedding_hnsw", table_name="job_embeddings")
    op.drop_index(op.f("ix_job_embeddings_job_id"), table_name="job_embeddings")
    op.drop_table("job_embeddings")

    op.drop_index(op.f("ix_jobs_org_id"), table_name="jobs")
    op.drop_table("jobs")
