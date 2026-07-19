"""Job description DTOs (§10, §15)."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class JobCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    raw_text: str = Field(min_length=1, max_length=20_000)


class JobResponse(BaseModel):
    id: uuid.UUID
    title: str
    raw_text: str
    created_at: datetime
