"""AI resume-match endpoints (§11, §16, M4; extended in Milestone 3 and 4)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_permissions
from app.api.v1.schemas.envelope import Envelope, envelope
from app.api.v1.schemas.match import (
    JobMatchRequest,
    JobMatchResponse,
    MatchRequest,
    MatchResponse,
    ModelInfoResponse,
)
from app.core.errors import NotFoundError
from app.ml.explain import ModelMetadataUnavailableError, get_model_info
from app.models.candidate import Candidate
from app.models.match_result import MatchResult
from app.models.user import User
from app.services.match_service import MatchService

router = APIRouter()

_require_generate = require_permissions("reports:generate")
_require_read = require_permissions("reports:read")


def _match_response(match: MatchResult, candidate: Candidate) -> MatchResponse:
    return MatchResponse(
        job_id=match.job_id,
        candidate_id=match.candidate_id,
        full_name=candidate.full_name,
        current_title=candidate.current_title,
        overall_score=match.overall_score,
        semantic_score=match.semantic_score,
        skill_score=match.skill_score,
        experience_score=match.experience_score,
        education_score=match.education_score,
        matched_skills=match.matched_skills,
        missing_skills=match.missing_skills,
        candidate_years=match.candidate_years,
        required_years=match.required_years,
        strengths=match.strengths,
        weaknesses=match.weaknesses,
        hiring_recommendation=match.hiring_recommendation,
        confidence_score=match.confidence_score,
        explanation=match.explanation,
        explanation_model=match.explanation_model,
        ml_probability=match.ml_probability,
        ml_suitability_score=match.ml_suitability_score,
        ml_model_version=match.ml_model_version,
    )


@router.post("", response_model=Envelope[MatchResponse])
async def create_match(
    payload: MatchRequest,
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(_require_generate),
) -> Envelope[MatchResponse]:
    service = MatchService(session)
    match = await service.compute_match(
        org_id=current_user.org_id, job_id=payload.job_id, candidate_id=payload.candidate_id
    )
    candidate = await service.candidates.get_by_id(current_user.org_id, payload.candidate_id)
    assert candidate is not None  # compute_match already validated it exists
    return envelope(_match_response(match, candidate))


@router.post("/by-job", response_model=Envelope[JobMatchResponse])
async def match_candidates_for_job(
    payload: JobMatchRequest,
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(_require_generate),
) -> Envelope[JobMatchResponse]:
    """Milestone 3/4 workflow: retrieve the job, reuse the existing pgvector
    search to pick the top-N candidate pool, then run full match analysis
    (score breakdown, strengths/weaknesses, recommendation, confidence,
    LLM explanation, and the trained suitability model's probability) on
    each — ranked by the model's predicted probability (§ MatchService
    .rank_candidates_for_job)."""
    ranked = await MatchService(session).rank_candidates_for_job(
        org_id=current_user.org_id, job_id=payload.job_id, limit=payload.limit
    )
    if ranked is None:
        raise NotFoundError("Job not found.")

    results = [_match_response(r.match, r.candidate) for r in ranked]
    return envelope(JobMatchResponse(job_id=payload.job_id, results=results))


@router.get("/model-info", response_model=Envelope[ModelInfoResponse])
async def get_suitability_model_info(
    current_user: User = Depends(_require_read),
) -> Envelope[ModelInfoResponse]:
    """Milestone 4: the trained suitability model's own card — which
    algorithm won (Logistic Regression / Random Forest / XGBoost), every
    candidate's evaluation metrics, and global feature importances. Backs
    the "Feature importance" / model-comparison display on the frontend's
    Match Results page."""
    try:
        info = get_model_info()
    except ModelMetadataUnavailableError as exc:
        raise NotFoundError(str(exc)) from exc

    return envelope(
        ModelInfoResponse(
            algorithm=info.algorithm,
            feature_names=info.feature_names,
            feature_importance=info.feature_importance,
            candidate_metrics=info.candidate_metrics,
            dataset_size=info.dataset_size,
            train_size=info.train_size,
            test_size=info.test_size,
            positive_rate=info.positive_rate,
            trained_at=info.trained_at,
        )
    )
