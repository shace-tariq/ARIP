"""AI resume-match DTOs (§11, §15, M4)."""

from __future__ import annotations

import uuid

from pydantic import BaseModel


class MatchRequest(BaseModel):
    job_id: uuid.UUID
    candidate_id: uuid.UUID


class MatchResponse(BaseModel):
    job_id: uuid.UUID
    candidate_id: uuid.UUID
    overall_score: float
    semantic_score: float
    skill_score: float
    experience_score: float
    matched_skills: list[str]
    missing_skills: list[str]
    candidate_years: int | None
    required_years: int | None
    explanation: str
    explanation_model: str
