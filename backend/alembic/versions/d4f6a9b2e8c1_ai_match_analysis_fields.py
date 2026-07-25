"""ai_match_analysis_fields

Revision ID: d4f6a9b2e8c1
Revises: c1d9e5a7b3f2
Create Date: 2026-07-28 00:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d4f6a9b2e8c1"
down_revision: str | None = "c1d9e5a7b3f2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("match_results", sa.Column("education_score", sa.Float(), server_default="1.0"))
    op.add_column(
        "match_results", sa.Column("strengths", sa.JSON(), nullable=False, server_default="[]")
    )
    op.add_column(
        "match_results", sa.Column("weaknesses", sa.JSON(), nullable=False, server_default="[]")
    )
    op.add_column(
        "match_results",
        sa.Column("hiring_recommendation", sa.String(length=50), server_default=""),
    )
    op.add_column("match_results", sa.Column("confidence_score", sa.Float(), server_default="0.0"))

    op.alter_column("match_results", "education_score", nullable=False, server_default=None)
    op.alter_column("match_results", "strengths", server_default=None)
    op.alter_column("match_results", "weaknesses", server_default=None)
    op.alter_column("match_results", "hiring_recommendation", nullable=False, server_default=None)
    op.alter_column("match_results", "confidence_score", nullable=False, server_default=None)


def downgrade() -> None:
    op.drop_column("match_results", "confidence_score")
    op.drop_column("match_results", "hiring_recommendation")
    op.drop_column("match_results", "weaknesses")
    op.drop_column("match_results", "strengths")
    op.drop_column("match_results", "education_score")
