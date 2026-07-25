"""Job description DTOs (§10, §15, Milestone 2 job management)."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class JobWriteRequest(BaseModel):
    """Shared shape for create (POST) and full-replace update (PUT)."""

    title: str = Field(min_length=1, max_length=255)
    department: str = Field(default="", max_length=255)
    description: str = Field(default="", max_length=20_000)
    required_skills: list[str] = Field(default_factory=list)
    preferred_skills: list[str] = Field(default_factory=list)
    minimum_experience: int | None = Field(default=None, ge=0)
    education: str = Field(default="", max_length=255)
    employment_type: str = Field(default="", max_length=50)
    location: str = Field(default="", max_length=255)
    salary_range: str = Field(default="", max_length=100)


class JobResponse(BaseModel):
    id: uuid.UUID
    title: str
    department: str
    description: str
    required_skills: list[str]
    preferred_skills: list[str]
    minimum_experience: int | None
    education: str
    employment_type: str
    location: str
    salary_range: str
    created_at: datetime
    updated_at: datetime


class JobListResponse(BaseModel):
    items: list[JobResponse]
    total: int
    limit: int
    offset: int


class DeleteJobResponse(BaseModel):
    detail: str
