"""Resume upload + status endpoints (§9, §16).

Upload is synchronous end-to-end (§9 portfolio-scope simplification): by
the time this handler returns, the resume has been parsed, embedded, and
the candidate record created — no background worker or job queue.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_permissions
from app.api.v1.schemas.envelope import Envelope, envelope
from app.api.v1.schemas.resume import (
    DeleteResumeResponse,
    ResumeListResponse,
    ResumePreviewResponse,
    ResumeResponse,
)
from app.core.errors import NotFoundError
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
        file_size_bytes=resume.file_size_bytes,
        text_char_count=resume.text_char_count,
        used_ocr=resume.used_ocr,
        error_message=resume.error_message,
        candidate_id=candidate.id if candidate else None,
        created_at=resume.created_at,
        updated_at=resume.updated_at,
    )


@router.post("", response_model=Envelope[ResumeResponse], status_code=status.HTTP_200_OK)
async def upload_resume(
    file: UploadFile,
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(_require_write),
) -> Envelope[ResumeResponse]:
    data = await file.read()
    result = await ResumeService(session).upload_and_process(
        org_id=current_user.org_id,
        uploaded_by=current_user.id,
        filename=file.filename or "upload",
        data=data,
    )
    return envelope(await _resume_response(session, result.resume))


@router.get("", response_model=Envelope[ResumeListResponse])
async def list_resumes(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(_require_read),
) -> Envelope[ResumeListResponse]:
    resumes = await ResumeService(session).list_resumes(
        current_user.org_id, limit=limit, offset=offset
    )
    return envelope(
        ResumeListResponse(
            items=[await _resume_response(session, resume) for resume in resumes],
            limit=limit,
            offset=offset,
        )
    )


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


@router.get("/{resume_id}/preview", response_model=Envelope[ResumePreviewResponse])
async def preview_resume(
    resume_id: uuid.UUID,
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(_require_read),
) -> Envelope[ResumePreviewResponse]:
    resume = await ResumeService(session).get_status(current_user.org_id, resume_id)
    if resume is None:
        raise NotFoundError("Resume not found.")
    return envelope(
        ResumePreviewResponse(
            id=resume.id,
            original_filename=resume.original_filename,
            status=resume.status,
            raw_text=resume.raw_text,
            text_char_count=resume.text_char_count,
        )
    )


@router.put("/{resume_id}", response_model=Envelope[ResumeResponse])
async def replace_resume(
    resume_id: uuid.UUID,
    file: UploadFile,
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(_require_write),
) -> Envelope[ResumeResponse]:
    data = await file.read()
    resume = await ResumeService(session).replace_and_process(
        org_id=current_user.org_id,
        resume_id=resume_id,
        uploaded_by=current_user.id,
        filename=file.filename or "upload",
        data=data,
    )
    if resume is None:
        raise NotFoundError("Resume not found.")
    return envelope(await _resume_response(session, resume))


@router.delete("/{resume_id}", response_model=Envelope[DeleteResumeResponse])
async def delete_resume(
    resume_id: uuid.UUID,
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(_require_write),
) -> Envelope[DeleteResumeResponse]:
    deleted = await ResumeService(session).delete_resume(current_user.org_id, resume_id)
    if not deleted:
        raise NotFoundError("Resume not found.")
    return envelope(DeleteResumeResponse(detail="Resume deleted."))
