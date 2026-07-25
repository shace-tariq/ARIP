"""resume_management_metadata

Revision ID: b8a2f6c4d1e0
Revises: 9d4e2a7f1c83
Create Date: 2026-07-22 00:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b8a2f6c4d1e0"
down_revision: str | None = "9d4e2a7f1c83"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "resumes",
        sa.Column("file_size_bytes", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "resumes",
        sa.Column("text_char_count", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "resumes",
        sa.Column("used_ocr", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.alter_column("resumes", "file_size_bytes", server_default=None)
    op.alter_column("resumes", "text_char_count", server_default=None)
    op.alter_column("resumes", "used_ocr", server_default=None)


def downgrade() -> None:
    op.drop_column("resumes", "used_ocr")
    op.drop_column("resumes", "text_char_count")
    op.drop_column("resumes", "file_size_bytes")
