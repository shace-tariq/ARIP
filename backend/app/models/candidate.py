"""Candidate model (§6, §9) — the structured entity extracted from a resume.

`structured` holds the full extraction payload (education, work history,
certifications, raw skills) as JSON; `candidate_skills` is the normalized,
queryable projection of the skills portion (§6).
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, Float, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.candidate_skill import CandidateSkill
    from app.models.resume import Resume
    from app.models.resume_embedding import ResumeEmbedding


class Candidate(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "candidates"

    resume_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("resumes.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    org_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    full_name: Mapped[str] = mapped_column(String(255), default="")
    email: Mapped[str] = mapped_column(String(320), default="")
    phone: Mapped[str] = mapped_column(String(64), default="")
    location: Mapped[str] = mapped_column(String(255), default="")
    years_experience: Mapped[int | None] = mapped_column(Integer, default=None)
    current_title: Mapped[str] = mapped_column(String(255), default="")
    seniority: Mapped[str] = mapped_column(String(32), default="")  # junior|mid|senior|lead|""
    summary: Mapped[str] = mapped_column(Text, default="")
    # education, work history, certifications, raw skills (§9 step 4).
    structured: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    parse_confidence: Mapped[float] = mapped_column(Float, default=0.0)

    # eager (selectin), matching skills/embeddings below — Milestone 4's
    # suitability-model features need `resume.raw_text` (resume length,
    # certifications, keyword overlap), and a plain lazy relationship would
    # raise MissingGreenlet if accessed under AsyncSession without this.
    resume: Mapped[Resume] = relationship(back_populates="candidate", lazy="selectin")
    skills: Mapped[list[CandidateSkill]] = relationship(
        back_populates="candidate", cascade="all, delete-orphan", lazy="selectin"
    )
    embeddings: Mapped[list[ResumeEmbedding]] = relationship(
        back_populates="candidate", cascade="all, delete-orphan", lazy="selectin"
    )
