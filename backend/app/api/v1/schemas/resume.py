"""Resume/candidate DTOs (§9, §15)."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel


class ResumeResponse(BaseModel):
    id: uuid.UUID
    status: str
    original_filename: str
    mime_type: str
    error_message: str
    candidate_id: uuid.UUID | None = None
    created_at: datetime
    updated_at: datetime


class CandidateSkillResponse(BaseModel):
    canonical_name: str
    evidence: str
    source: str


class CandidateResponse(BaseModel):
    id: uuid.UUID
    resume_id: uuid.UUID
    full_name: str
    email: str
    phone: str
    location: str
    years_experience: int | None
    current_title: str
    summary: str
    parse_confidence: float
    skills: list[CandidateSkillResponse]
    created_at: datetime
