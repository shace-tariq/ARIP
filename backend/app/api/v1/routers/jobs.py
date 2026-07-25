"""Job description endpoints (§10, §16, Milestone 2 job management)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_permissions
from app.api.v1.schemas.envelope import Envelope, envelope
from app.api.v1.schemas.job import (
    DeleteJobResponse,
    JobListResponse,
    JobResponse,
    JobWriteRequest,
)
from app.core.errors import NotFoundError
from app.models.job import Job
from app.models.user import User
from app.services.job_service import JobFields, JobService

router = APIRouter()

_require_write = require_permissions("jobs:write")
_require_read = require_permissions("jobs:read")


def _fields(payload: JobWriteRequest) -> JobFields:
    return JobFields(
        title=payload.title,
        department=payload.department,
        description=payload.description,
        required_skills=payload.required_skills,
        preferred_skills=payload.preferred_skills,
        minimum_experience=payload.minimum_experience,
        education=payload.education,
        employment_type=payload.employment_type,
        location=payload.location,
        salary_range=payload.salary_range,
    )


def _job_response(job: Job) -> JobResponse:
    return JobResponse(
        id=job.id,
        title=job.title,
        department=job.department,
        description=job.description,
        required_skills=job.required_skills,
        preferred_skills=job.preferred_skills,
        minimum_experience=job.minimum_experience,
        education=job.education,
        employment_type=job.employment_type,
        location=job.location,
        salary_range=job.salary_range,
        created_at=job.created_at,
        updated_at=job.updated_at,
    )


@router.post("", response_model=Envelope[JobResponse], status_code=status.HTTP_201_CREATED)
async def create_job(
    payload: JobWriteRequest,
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(_require_write),
) -> Envelope[JobResponse]:
    job = await JobService(session).create(
        org_id=current_user.org_id, created_by=current_user.id, fields=_fields(payload)
    )
    return envelope(_job_response(job))


@router.get("", response_model=Envelope[JobListResponse])
async def list_jobs(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    search: str | None = Query(default=None, max_length=255),
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(_require_read),
) -> Envelope[JobListResponse]:
    jobs, total = await JobService(session).list_jobs(
        current_user.org_id, limit=limit, offset=offset, search=search
    )
    return envelope(
        JobListResponse(
            items=[_job_response(job) for job in jobs], total=total, limit=limit, offset=offset
        )
    )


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


@router.put("/{job_id}", response_model=Envelope[JobResponse])
async def update_job(
    job_id: uuid.UUID,
    payload: JobWriteRequest,
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(_require_write),
) -> Envelope[JobResponse]:
    job = await JobService(session).update(
        org_id=current_user.org_id, job_id=job_id, fields=_fields(payload)
    )
    if job is None:
        raise NotFoundError("Job not found.")
    return envelope(_job_response(job))


@router.delete("/{job_id}", response_model=Envelope[DeleteJobResponse])
async def delete_job(
    job_id: uuid.UUID,
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(_require_write),
) -> Envelope[DeleteJobResponse]:
    deleted = await JobService(session).delete(current_user.org_id, job_id)
    if not deleted:
        raise NotFoundError("Job not found.")
    return envelope(DeleteJobResponse(detail="Job deleted."))
