"""job_management_metadata

Revision ID: c1d9e5a7b3f2
Revises: b8a2f6c4d1e0
Create Date: 2026-07-25 00:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c1d9e5a7b3f2"
down_revision: str | None = "b8a2f6c4d1e0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("jobs", sa.Column("department", sa.String(length=255), server_default=""))
    op.add_column("jobs", sa.Column("description", sa.Text(), server_default=""))
    op.add_column(
        "jobs", sa.Column("required_skills", sa.JSON(), nullable=False, server_default="[]")
    )
    op.add_column(
        "jobs", sa.Column("preferred_skills", sa.JSON(), nullable=False, server_default="[]")
    )
    op.add_column("jobs", sa.Column("minimum_experience", sa.Integer(), nullable=True))
    op.add_column("jobs", sa.Column("education", sa.String(length=255), server_default=""))
    op.add_column("jobs", sa.Column("employment_type", sa.String(length=50), server_default=""))
    op.add_column("jobs", sa.Column("location", sa.String(length=255), server_default=""))
    op.add_column("jobs", sa.Column("salary_range", sa.String(length=100), server_default=""))

    op.alter_column("jobs", "department", nullable=False, server_default=None)
    op.alter_column("jobs", "description", nullable=False, server_default=None)
    op.alter_column("jobs", "required_skills", server_default=None)
    op.alter_column("jobs", "preferred_skills", server_default=None)
    op.alter_column("jobs", "education", nullable=False, server_default=None)
    op.alter_column("jobs", "employment_type", nullable=False, server_default=None)
    op.alter_column("jobs", "location", nullable=False, server_default=None)
    op.alter_column("jobs", "salary_range", nullable=False, server_default=None)


def downgrade() -> None:
    op.drop_column("jobs", "salary_range")
    op.drop_column("jobs", "location")
    op.drop_column("jobs", "employment_type")
    op.drop_column("jobs", "education")
    op.drop_column("jobs", "minimum_experience")
    op.drop_column("jobs", "preferred_skills")
    op.drop_column("jobs", "required_skills")
    op.drop_column("jobs", "description")
    op.drop_column("jobs", "department")
