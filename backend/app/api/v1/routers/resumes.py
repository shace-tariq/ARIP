"""Resume upload + status endpoints (§9, §16)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_queue, require_permissions
from app.api.v1.schemas.envelope import Envelope, envelope
from app.api.v1.schemas.resume import ResumeResponse
from app.core.errors import NotFoundError
from app.core.queue import JobQueue
from app.models.resume import Resume
from app.models.user import User
from app.repositories.candidate import CandidateRepository
from app.services.resume_service import ResumeService

router = APIRouter()

_require_write = require_permissions("candidates:write")
_require_read = require_permissions("candidates:read")


async def _resume_response(session: AsyncSession, resume: Resume) -> ResumeResponse:
    candidate = await CandidateRepository(session).get_by_resume_id(resume.id)
    return ResumeResponse(
        id=resume.id,
        status=resume.status,
        original_filename=resume.original_filename,
        mime_type=resume.mime_type,
        error_message=resume.error_message,
        candidate_id=candidate.id if candidate else None,
        created_at=resume.created_at,
        updated_at=resume.updated_at,
    )


@router.post(
    "",
    response_model=Envelope[ResumeResponse],
    status_code=status.HTTP_202_ACCEPTED,
)
async def upload_resume(
    file: UploadFile,
    session: AsyncSession = Depends(get_db),
    queue: JobQueue = Depends(get_queue),
    current_user: User = Depends(_require_write),
) -> Envelope[ResumeResponse]:
    data = await file.read()
    result = await ResumeService(session).upload(
        org_id=current_user.org_id,
        uploaded_by=current_user.id,
        filename=file.filename or "upload",
        data=data,
    )
    if result.is_new:
        await queue.enqueue_job("parse_resume", str(result.resume.id))
        # The queue may have run the job inline (tests) or asynchronously
        # (production); refresh so the response reflects whatever committed.
        await session.refresh(result.resume)
    return envelope(await _resume_response(session, result.resume))


@router.get("/{resume_id}", response_model=Envelope[ResumeResponse])
async def get_resume_status(
    resume_id: uuid.UUID,
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(_require_read),
) -> Envelope[ResumeResponse]:
    resume = await ResumeService(session).get_status(current_user.org_id, resume_id)
    if resume is None:
        raise NotFoundError("Resume not found.")
    return envelope(await _resume_response(session, resume))
