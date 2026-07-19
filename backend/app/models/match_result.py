"""AI resume-match result (§11, M4) — simplified from the full §6
match_runs/match_results pair into one table (no batch-run tracking) per
the ML-portfolio scope: a direct candidate-vs-job match, computed on
demand, not a persisted ranking batch.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import JSON, Float, ForeignKey, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class MatchResult(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "match_results"
    __table_args__ = (UniqueConstraint("job_id", "candidate_id", name="uq_match_job_candidate"),)

    org_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    job_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    candidate_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("candidates.id", ondelete="CASCADE"), nullable=False, index=True
    )

    # §11 feature breakdown — a transparent weighted fusion, not a black box.
    overall_score: Mapped[float] = mapped_column(Float, nullable=False)
    semantic_score: Mapped[float] = mapped_column(Float, nullable=False)
    skill_score: Mapped[float] = mapped_column(Float, nullable=False)
    experience_score: Mapped[float] = mapped_column(Float, nullable=False)

    matched_skills: Mapped[list[str]] = mapped_column(JSON, default=list)
    missing_skills: Mapped[list[str]] = mapped_column(JSON, default=list)
    candidate_years: Mapped[int | None] = mapped_column(Integer, default=None)
    required_years: Mapped[int | None] = mapped_column(Integer, default=None)

    explanation: Mapped[str] = mapped_column(Text, default="")
    explanation_model: Mapped[str] = mapped_column(String(100), default="")
    explanation_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
