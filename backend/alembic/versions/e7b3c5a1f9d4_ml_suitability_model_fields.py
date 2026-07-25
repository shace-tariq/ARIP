"""ml_suitability_model_fields

Revision ID: e7b3c5a1f9d4
Revises: d4f6a9b2e8c1
Create Date: 2026-07-30 00:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e7b3c5a1f9d4"
down_revision: str | None = "d4f6a9b2e8c1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("match_results", sa.Column("ml_probability", sa.Float(), server_default="0.0"))
    op.add_column(
        "match_results", sa.Column("ml_suitability_score", sa.Float(), server_default="0.0")
    )
    op.add_column(
        "match_results", sa.Column("ml_model_version", sa.String(length=100), server_default="")
    )

    op.alter_column("match_results", "ml_probability", nullable=False, server_default=None)
    op.alter_column("match_results", "ml_suitability_score", nullable=False, server_default=None)
    op.alter_column("match_results", "ml_model_version", nullable=False, server_default=None)


def downgrade() -> None:
    op.drop_column("match_results", "ml_model_version")
    op.drop_column("match_results", "ml_suitability_score")
    op.drop_column("match_results", "ml_probability")
