"""Job description model (§6, §10) — trimmed for the ML-portfolio scope.

Only `title` + `raw_text` are persisted; required skills and experience are
derived on the fly from `raw_text` via the same `SkillDictionary`/regex
heuristics used for resumes (§9) rather than a separate structured
extraction + `job_skills` table — deliberately simpler than the full §6
schema given the M3/M4 priority shift toward search/matching over ingestion
infrastructure.
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.job_embedding import JobEmbedding


class Job(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "jobs"

    org_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)

    embeddings: Mapped[list[JobEmbedding]] = relationship(
        back_populates="job", cascade="all, delete-orphan"
    )
