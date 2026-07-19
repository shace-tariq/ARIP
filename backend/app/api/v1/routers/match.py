"""AI resume-match endpoint (§11, §16, M4)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_permissions
from app.api.v1.schemas.envelope import Envelope, envelope
from app.api.v1.schemas.match import MatchRequest, MatchResponse
from app.models.match_result import MatchResult
from app.models.user import User
from app.services.match_service import MatchService

router = APIRouter()

_require_generate = require_permissions("reports:generate")


def _match_response(match: MatchResult) -> MatchResponse:
    return MatchResponse(
        job_id=match.job_id,
        candidate_id=match.candidate_id,
        overall_score=match.overall_score,
        semantic_score=match.semantic_score,
        skill_score=match.skill_score,
        experience_score=match.experience_score,
        matched_skills=match.matched_skills,
        missing_skills=match.missing_skills,
        candidate_years=match.candidate_years,
        required_years=match.required_years,
        explanation=match.explanation,
        explanation_model=match.explanation_model,
    )


@router.post("", response_model=Envelope[MatchResponse])
async def create_match(
    payload: MatchRequest,
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(_require_generate),
) -> Envelope[MatchResponse]:
    match = await MatchService(session).compute_match(
        org_id=current_user.org_id, job_id=payload.job_id, candidate_id=payload.candidate_id
    )
    return envelope(_match_response(match))
