"""Candidate read endpoint (§9, §16)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_permissions
from app.api.v1.schemas.envelope import Envelope, envelope
from app.api.v1.schemas.resume import CandidateResponse, CandidateSkillResponse
from app.core.errors import NotFoundError
from app.models.candidate import Candidate
from app.models.user import User
from app.repositories.candidate import CandidateRepository

router = APIRouter()

_require_read = require_permissions("candidates:read")


def _candidate_response(candidate: Candidate) -> CandidateResponse:
    return CandidateResponse(
        id=candidate.id,
        resume_id=candidate.resume_id,
        full_name=candidate.full_name,
        email=candidate.email,
        phone=candidate.phone,
        location=candidate.location,
        years_experience=candidate.years_experience,
        current_title=candidate.current_title,
        summary=candidate.summary,
        parse_confidence=candidate.parse_confidence,
        skills=[
            CandidateSkillResponse(
                canonical_name=link.skill.canonical_name,
                evidence=link.evidence,
                source=link.source,
            )
            for link in candidate.skills
        ],
        created_at=candidate.created_at,
    )


@router.get("/{candidate_id}", response_model=Envelope[CandidateResponse])
async def get_candidate(
    candidate_id: uuid.UUID,
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(_require_read),
) -> Envelope[CandidateResponse]:
    candidate = await CandidateRepository(session).get_by_id(current_user.org_id, candidate_id)
    if candidate is None:
        raise NotFoundError("Candidate not found.")
    return envelope(_candidate_response(candidate))
