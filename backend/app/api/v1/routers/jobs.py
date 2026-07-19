"""Job description endpoints (§10, §16)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_permissions
from app.api.v1.schemas.envelope import Envelope, envelope
from app.api.v1.schemas.job import JobCreateRequest, JobResponse
from app.core.errors import NotFoundError
from app.models.job import Job
from app.models.user import User
from app.services.job_service import JobService

router = APIRouter()

_require_write = require_permissions("jobs:write")
_require_read = require_permissions("jobs:read")


def _job_response(job: Job) -> JobResponse:
    return JobResponse(id=job.id, title=job.title, raw_text=job.raw_text, created_at=job.created_at)


@router.post("", response_model=Envelope[JobResponse], status_code=status.HTTP_201_CREATED)
async def create_job(
    payload: JobCreateRequest,
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(_require_write),
) -> Envelope[JobResponse]:
    job = await JobService(session).create(
        org_id=current_user.org_id,
        created_by=current_user.id,
        title=payload.title,
        raw_text=payload.raw_text,
    )
    return envelope(_job_response(job))


@router.get("/{job_id}", response_model=Envelope[JobResponse])
async def get_job(
    job_id: uuid.UUID,
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(_require_read),
) -> Envelope[JobResponse]:
    job = await JobService(session).get(current_user.org_id, job_id)
    if job is None:
        raise NotFoundError("Job not found.")
    return envelope(_job_response(job))
