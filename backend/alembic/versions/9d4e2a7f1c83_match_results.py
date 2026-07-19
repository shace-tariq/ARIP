"""match_results

Revision ID: 9d4e2a7f1c83
Revises: 7a3f9c21b6de
Create Date: 2026-07-19 19:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "9d4e2a7f1c83"
down_revision: str | None = "7a3f9c21b6de"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "match_results",
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("candidate_id", sa.Uuid(), nullable=False),
        sa.Column("overall_score", sa.Float(), nullable=False),
        sa.Column("semantic_score", sa.Float(), nullable=False),
        sa.Column("skill_score", sa.Float(), nullable=False),
        sa.Column("experience_score", sa.Float(), nullable=False),
        sa.Column("matched_skills", sa.JSON(), nullable=False),
        sa.Column("missing_skills", sa.JSON(), nullable=False),
        sa.Column("candidate_years", sa.Integer(), nullable=True),
        sa.Column("required_years", sa.Integer(), nullable=True),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("explanation_model", sa.String(length=100), nullable=False),
        sa.Column("explanation_metadata", sa.JSON(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["org_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["candidate_id"], ["candidates.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("job_id", "candidate_id", name="uq_match_job_candidate"),
    )
    op.create_index(op.f("ix_match_results_org_id"), "match_results", ["org_id"], unique=False)
    op.create_index(op.f("ix_match_results_job_id"), "match_results", ["job_id"], unique=False)
    op.create_index(
        op.f("ix_match_results_candidate_id"), "match_results", ["candidate_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_match_results_candidate_id"), table_name="match_results")
    op.drop_index(op.f("ix_match_results_job_id"), table_name="match_results")
    op.drop_index(op.f("ix_match_results_org_id"), table_name="match_results")
    op.drop_table("match_results")
