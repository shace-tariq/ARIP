"""AI resume-match DTOs (§11, §15, M4; extended in Milestone 3 and 4)."""

from __future__ import annotations

import uuid

from pydantic import BaseModel, Field


class MatchRequest(BaseModel):
    job_id: uuid.UUID
    candidate_id: uuid.UUID


class MatchResponse(BaseModel):
    job_id: uuid.UUID
    candidate_id: uuid.UUID
    full_name: str
    current_title: str
    overall_score: float
    semantic_score: float
    skill_score: float
    experience_score: float
    education_score: float
    matched_skills: list[str]
    missing_skills: list[str]
    candidate_years: int | None
    required_years: int | None
    strengths: list[str]
    weaknesses: list[str]
    hiring_recommendation: str
    confidence_score: float
    explanation: str
    explanation_model: str
    # Milestone 4 — trained candidate-suitability model.
    ml_probability: float
    ml_suitability_score: float
    ml_model_version: str


class JobMatchRequest(BaseModel):
    job_id: uuid.UUID
    limit: int = Field(default=10, ge=1, le=50)


class JobMatchResponse(BaseModel):
    job_id: uuid.UUID
    results: list[MatchResponse]


class ModelMetricsResponse(BaseModel):
    accuracy: float
    precision: float
    recall: float
    f1: float
    roc_auc: float


class ModelInfoResponse(BaseModel):
    algorithm: str
    feature_names: list[str]
    feature_importance: dict[str, float]
    candidate_metrics: dict[str, ModelMetricsResponse]
    dataset_size: int
    train_size: int
    test_size: int
    positive_rate: float
    trained_at: str
