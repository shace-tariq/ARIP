"""Semantic search DTOs (§7, §15)."""

from __future__ import annotations

import uuid

from pydantic import BaseModel, Field


class SearchRequest(BaseModel):
    job_id: uuid.UUID
    limit: int = Field(default=10, ge=1, le=100)


class SearchResultItem(BaseModel):
    candidate_id: uuid.UUID
    full_name: str
    current_title: str
    email: str
    score: float  # cosine similarity, [-1, 1] (typically (0, 1] in practice)


class SearchResponse(BaseModel):
    job_id: uuid.UUID
    results: list[SearchResultItem]
