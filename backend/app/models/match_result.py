"""AI resume-match result (§11, M4; extended in Milestone 3) — simplified
from the full §6 match_runs/match_results pair into one table (no
batch-run tracking) per the ML-portfolio scope: a direct candidate-vs-job
match, computed on demand, not a persisted ranking batch.

Milestone 3 added `education_score`, `strengths`, `weaknesses`,
`hiring_recommendation`, and `confidence_score` — all still computed
deterministically in `MatchService` (heuristics over already-known facts),
not by an LLM or a trained model, consistent with the "LLMs narrate facts,
they don't invent them" principle already used for `explanation`.

Milestone 4 added `ml_probability`/`ml_suitability_score`/`ml_model_version`
— the first fields in this table backed by an actual trained model
(`app.ml.ranking`'s scikit-learn/XGBoost candidate-suitability classifier,
see docs/ML_PIPELINE.md), as opposed to every score above, which are
transparent heuristics/weighted fusions.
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
    education_score: Mapped[float] = mapped_column(Float, default=1.0)

    matched_skills: Mapped[list[str]] = mapped_column(JSON, default=list)
    missing_skills: Mapped[list[str]] = mapped_column(JSON, default=list)
    candidate_years: Mapped[int | None] = mapped_column(Integer, default=None)
    required_years: Mapped[int | None] = mapped_column(Integer, default=None)

    strengths: Mapped[list[str]] = mapped_column(JSON, default=list)
    weaknesses: Mapped[list[str]] = mapped_column(JSON, default=list)
    hiring_recommendation: Mapped[str] = mapped_column(String(50), default="")
    confidence_score: Mapped[float] = mapped_column(Float, default=0.0)

    explanation: Mapped[str] = mapped_column(Text, default="")
    explanation_model: Mapped[str] = mapped_column(String(100), default="")
    explanation_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    # Milestone 4 — trained candidate-suitability model (see docs/ML_PIPELINE.md).
    ml_probability: Mapped[float] = mapped_column(Float, default=0.0)
    ml_suitability_score: Mapped[float] = mapped_column(Float, default=0.0)
    ml_model_version: Mapped[str] = mapped_column(String(100), default="")
