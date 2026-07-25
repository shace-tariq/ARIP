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
    file_size_bytes: int
    text_char_count: int
    used_ocr: bool
    error_message: str
    candidate_id: uuid.UUID | None = None
    created_at: datetime
    updated_at: datetime


class ResumeListResponse(BaseModel):
    items: list[ResumeResponse]
    limit: int
    offset: int


class ResumePreviewResponse(BaseModel):
    id: uuid.UUID
    original_filename: str
    status: str
    raw_text: str
    text_char_count: int


class DeleteResumeResponse(BaseModel):
    detail: str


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
