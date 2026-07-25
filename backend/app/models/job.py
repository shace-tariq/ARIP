"""Job description model (§6, §10, Milestone 2 job management).

Structured fields (department, description, required/preferred skills,
minimum experience, education, employment type, location, salary range) are
the source of truth for the job-management UI/API. `raw_text` remains an
internal, server-composed column (see `app.services.job_service
._compose_raw_text`) so the existing embedding/search/match code — which
reads `job.raw_text`/`job.title` via `SkillDictionary.match()` and
`guess_years_experience()` — keeps working completely unchanged.
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import JSON, ForeignKey, Integer, String, Text, Uuid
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
    department: Mapped[str] = mapped_column(String(255), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    required_skills: Mapped[list[str]] = mapped_column(JSON, default=list)
    preferred_skills: Mapped[list[str]] = mapped_column(JSON, default=list)
    minimum_experience: Mapped[int | None] = mapped_column(Integer, default=None)
    education: Mapped[str] = mapped_column(String(255), default="")
    employment_type: Mapped[str] = mapped_column(String(50), default="")
    location: Mapped[str] = mapped_column(String(255), default="")
    salary_range: Mapped[str] = mapped_column(String(100), default="")
    # Composed from the structured fields above (§ job_service); never set
    # directly by API callers. Kept for the embedding/search/match pipeline.
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)

    embeddings: Mapped[list[JobEmbedding]] = relationship(
        back_populates="job", cascade="all, delete-orphan"
    )
