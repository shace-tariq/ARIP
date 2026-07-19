"""Resume ingestion service (§9).

Owns the upload use case: validation, dedup (§9 design point: idempotency
via file_hash), object-storage upload, and persisting the `resumes` row.
Enqueuing the parse job is the caller's responsibility (router), so the
service stays free of queue/transport concerns — consistent with
AuthService owning use cases, not HTTP/queue plumbing.
"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.core import storage
from app.core.config import get_settings
from app.core.errors import PayloadTooLargeError, UnsupportedMediaTypeError
from app.models.resume import STATUS_FAILED, STATUS_UPLOADED, Resume
from app.repositories.resume import ResumeRepository

_ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".png", ".jpg", ".jpeg"}

_MIME_BY_EXTENSION = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}


@dataclass(frozen=True)
class UploadResult:
    resume: Resume
    is_new: bool  # False when an existing (already-processed) resume was returned


def _extension(filename: str) -> str:
    dot = filename.rfind(".")
    return filename[dot:].lower() if dot != -1 else ""


class ResumeService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.resumes = ResumeRepository(session)

    async def upload(
        self,
        *,
        org_id: uuid.UUID,
        uploaded_by: uuid.UUID,
        filename: str,
        data: bytes,
    ) -> UploadResult:
        ext = _extension(filename)
        if ext not in _ALLOWED_EXTENSIONS:
            raise UnsupportedMediaTypeError(
                f"Unsupported file type '{ext or '(none)'}'. "
                f"Allowed: {', '.join(sorted(_ALLOWED_EXTENSIONS))}."
            )

        max_bytes = get_settings().max_upload_size_mb * 1024 * 1024
        if len(data) > max_bytes:
            raise PayloadTooLargeError(
                f"File exceeds the {get_settings().max_upload_size_mb} MB upload limit."
            )

        file_hash = hashlib.sha256(data).hexdigest()

        existing = await self.resumes.get_by_hash(org_id, file_hash)
        if existing is not None and existing.status != STATUS_FAILED:
            # Idempotent re-upload (§9): return the existing record, no reparse.
            return UploadResult(resume=existing, is_new=False)

        mime_type = _MIME_BY_EXTENSION[ext]
        # Generate the id explicitly (rather than relying on the mapper's
        # default=uuid.uuid4, which only resolves at flush time) so the
        # storage key is correct *before* the first flush — otherwise two
        # uploads in the same transaction would both key off `None` and
        # silently overwrite each other's object in storage.
        resume = existing or Resume(
            id=uuid.uuid4(),
            org_id=org_id,
            uploaded_by=uploaded_by,
            original_filename=filename,
            mime_type=mime_type,
            file_hash=file_hash,
            status=STATUS_UPLOADED,
        )
        storage_key = f"resumes/{org_id}/{resume.id}{ext}"
        resume.storage_key = storage_key
        resume.status = STATUS_UPLOADED
        resume.error_message = ""

        await storage.put_bytes(storage_key, data, mime_type)

        if existing is None:
            self.resumes.add(resume)
        await self.session.flush()
        await self.session.commit()
        return UploadResult(resume=resume, is_new=True)

    async def get_status(self, org_id: uuid.UUID, resume_id: uuid.UUID) -> Resume | None:
        return await self.resumes.get_by_id(org_id, resume_id)
