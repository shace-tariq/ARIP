"""Semantic search endpoint (§7, §16)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_permissions
from app.api.v1.schemas.envelope import Envelope, envelope
from app.api.v1.schemas.search import SearchRequest, SearchResponse, SearchResultItem
from app.core.errors import NotFoundError
from app.models.user import User
from app.services.search_service import SearchService

router = APIRouter()

_require_search = require_permissions("search:execute")


@router.post("", response_model=Envelope[SearchResponse])
async def search_resumes(
    payload: SearchRequest,
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(_require_search),
) -> Envelope[SearchResponse]:
    ranked = await SearchService(session).search_by_job(
        org_id=current_user.org_id, job_id=payload.job_id, limit=payload.limit
    )
    if ranked is None:
        raise NotFoundError("Job not found.")

    results = [
        SearchResultItem(
            candidate_id=r.candidate.id,
            full_name=r.candidate.full_name,
            current_title=r.candidate.current_title,
            email=r.candidate.email,
            score=round(r.score, 4),
        )
        for r in ranked
    ]
    return envelope(SearchResponse(job_id=payload.job_id, results=results))
