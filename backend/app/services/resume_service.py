"""Resume ingestion service (§9).

Portfolio-scope simplification: upload, text extraction (OCR fallback as
needed), structured/skill extraction, and embedding generation all happen
synchronously in one request/session — there is no background worker or
job queue. This trades "the API returns instantly" for "the demo has zero
moving infrastructure parts," which is the right trade for a project whose
purpose is to showcase the ML pipeline itself.

Idempotency is preserved from the original design (§9 dedup via
`file_hash`): a re-upload of an already-*parsed* file returns the existing
record without reprocessing; a previously *failed* upload is retried.
"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.core import storage
from app.core.config import get_settings
from app.core.errors import PayloadTooLargeError, UnsupportedMediaTypeError
from app.core.logging import get_logger
from app.ml.embedder import get_embedder
from app.ml.parser import (
    SkillDictionary,
    StructuredResume,
    extract_document_text,
    extract_structured,
)
from app.ml.parser.base import UnsupportedDocumentTypeError
from app.models.candidate import Candidate
from app.models.candidate_skill import CandidateSkill
from app.models.resume import STATUS_FAILED, STATUS_PARSED, STATUS_PARSING, STATUS_UPLOADED, Resume
from app.models.resume_embedding import CHUNK_FULL, CHUNK_SKILLS, CHUNK_SUMMARY, ResumeEmbedding
from app.repositories.audit_log import AuditLogRepository
from app.repositories.candidate import CandidateRepository
from app.repositories.resume import ResumeRepository
from app.repositories.resume_embedding import ResumeEmbeddingRepository
from app.repositories.skill import SkillRepository

_ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".png", ".jpg", ".jpeg"}
_MAX_ERROR_LEN = 1000
logger = get_logger(__name__)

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
    is_new: bool  # False when an already-parsed resume was returned unchanged


def _extension(filename: str) -> str:
    dot = filename.rfind(".")
    return filename[dot:].lower() if dot != -1 else ""


def _build_chunks(full_text: str, structured: StructuredResume) -> list[tuple[str, str]]:
    """Multi-granularity chunks (§7) — only the sections the heuristic
    extraction actually produces (no separate "experience" section yet)."""
    chunks = [(CHUNK_FULL, full_text)]
    if structured.summary:
        chunks.append((CHUNK_SUMMARY, structured.summary))
    if structured.skills:
        skills_text = ", ".join(s.canonical_name for s in structured.skills)
        chunks.append((CHUNK_SKILLS, skills_text))
    return chunks


class ResumeService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.resumes = ResumeRepository(session)
        self.candidates = CandidateRepository(session)
        self.skills = SkillRepository(session)
        self.embeddings = ResumeEmbeddingRepository(session)
        self.audit = AuditLogRepository(session)

    async def upload_and_process(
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
        if existing is not None and existing.status == STATUS_PARSED:
            # Idempotent re-upload (§9): identical file already processed.
            return UploadResult(resume=existing, is_new=False)

        mime_type = _MIME_BY_EXTENSION[ext]
        # Generate the id explicitly (rather than relying on the mapper's
        # default=uuid.uuid4, which only resolves at flush time) so the
        # storage key is correct before the first flush.
        resume = existing or Resume(
            id=uuid.uuid4(),
            org_id=org_id,
            uploaded_by=uploaded_by,
            original_filename=filename,
            mime_type=mime_type,
            file_size_bytes=len(data),
            file_hash=file_hash,
            status=STATUS_UPLOADED,
        )
        storage_key = f"resumes/{org_id}/{resume.id}{ext}"
        resume.original_filename = filename
        resume.mime_type = mime_type
        resume.file_size_bytes = len(data)
        resume.file_hash = file_hash
        resume.storage_key = storage_key
        resume.status = STATUS_PARSING
        resume.error_message = ""
        resume.text_char_count = 0
        resume.used_ocr = False

        await storage.put_bytes(storage_key, data, mime_type)

        if existing is None:
            self.resumes.add(resume)
        # Commit (not just flush) the "parsing" checkpoint before the parse
        # phase begins: if parsing fails and rolls back its own uncommitted
        # writes (candidate/skills/embeddings), the resume row must survive
        # that rollback so `_mark_failed` can update it to status=failed
        # rather than updating a row that was never durably persisted.
        await self.session.commit()

        await self._parse_and_embed(resume, data, filename)
        return UploadResult(resume=resume, is_new=True)

    async def list_resumes(self, org_id: uuid.UUID, *, limit: int, offset: int) -> list[Resume]:
        return await self.resumes.list_recent(org_id, limit=limit, offset=offset)

    async def get_status(self, org_id: uuid.UUID, resume_id: uuid.UUID) -> Resume | None:
        return await self.resumes.get_by_id(org_id, resume_id)

    async def replace_and_process(
        self,
        *,
        org_id: uuid.UUID,
        resume_id: uuid.UUID,
        uploaded_by: uuid.UUID,
        filename: str,
        data: bytes,
    ) -> Resume | None:
        resume = await self.resumes.get_by_id(org_id, resume_id)
        if resume is None:
            return None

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

        old_storage_key = resume.storage_key
        storage_key = f"resumes/{org_id}/{resume.id}{ext}"
        resume.uploaded_by = uploaded_by
        resume.original_filename = filename
        resume.mime_type = _MIME_BY_EXTENSION[ext]
        resume.file_size_bytes = len(data)
        resume.file_hash = hashlib.sha256(data).hexdigest()
        resume.storage_key = storage_key
        resume.status = STATUS_PARSING
        resume.error_message = ""
        resume.raw_text = ""
        resume.text_char_count = 0
        resume.used_ocr = False

        existing_candidate = await self.candidates.get_by_resume_id(resume.id)
        if existing_candidate is not None:
            await self.candidates.delete(existing_candidate)
            await self.session.flush()

        await storage.put_bytes(storage_key, data, resume.mime_type)
        if old_storage_key and old_storage_key != storage_key:
            await storage.delete_object(old_storage_key)

        await self.session.commit()
        await self._parse_and_embed(resume, data, filename)
        return resume

    async def delete_resume(self, org_id: uuid.UUID, resume_id: uuid.UUID) -> bool:
        resume = await self.resumes.get_by_id(org_id, resume_id)
        if resume is None:
            return False

        storage_key = resume.storage_key
        await self.resumes.delete(resume)
        await self.audit.record(
            action="resume.deleted",
            org_id=org_id,
            entity_type="resume",
            entity_id=str(resume_id),
        )
        await self.session.commit()

        if storage_key:
            try:
                await storage.delete_object(storage_key)
            except Exception as exc:  # noqa: BLE001 - DB delete is the source of truth
                logger.warning("resume.storage_delete_failed", key=storage_key, error=str(exc))
        return True

    # ------------------------------------------------------------------ #
    async def _parse_and_embed(self, resume: Resume, data: bytes, filename: str) -> None:
        """Extract -> structured extract -> persist candidate + skills ->
        embed chunks -> status=parsed. Any failure sets status=failed with a
        truncated error message; the row is retriable via re-upload (§9).
        """
        try:
            extracted = await extract_document_text(data, filename)

            all_skills = await self.skills.list_all()
            skill_by_name = {s.canonical_name: s for s in all_skills}
            dictionary = SkillDictionary([(s.canonical_name, s.aliases) for s in all_skills])
            structured = extract_structured(extracted.text, dictionary, used_ocr=extracted.used_ocr)

            candidate = await self.candidates.get_by_resume_id(resume.id)
            if candidate is None:
                candidate = Candidate(resume_id=resume.id, org_id=resume.org_id)
                self.candidates.add(candidate)

            candidate.full_name = structured.full_name
            candidate.email = structured.email
            candidate.phone = structured.phone
            candidate.years_experience = structured.years_experience
            candidate.summary = structured.summary
            candidate.parse_confidence = structured.parse_confidence
            candidate.structured = {
                "skills_raw": [s.canonical_name for s in structured.skills],
                "used_ocr": structured.used_ocr,
            }
            candidate.skills = [
                CandidateSkill(
                    skill_id=skill_by_name[m.canonical_name].id,
                    evidence=m.evidence,
                    source=m.source,
                )
                for m in structured.skills
                if m.canonical_name in skill_by_name
            ]

            # Candidate needs a persisted id before embedding rows can FK to it.
            await self.session.flush()

            embedder = get_embedder()
            chunks = _build_chunks(extracted.text, structured)
            vectors = await embedder.embed([content for _, content in chunks])
            embedding_rows = [
                ResumeEmbedding(
                    candidate_id=candidate.id,
                    chunk_type=chunk_type,
                    content=content,
                    embedding=vector,
                    model_version=embedder.model_name,
                )
                for (chunk_type, content), vector in zip(chunks, vectors, strict=True)
            ]
            await self.embeddings.replace_for_candidate(candidate.id, embedding_rows)

            resume.raw_text = extracted.text
            resume.text_char_count = len(extracted.text)
            resume.used_ocr = structured.used_ocr
            resume.status = STATUS_PARSED

            await self.audit.record(
                action="resume.parsed",
                org_id=resume.org_id,
                entity_type="resume",
                entity_id=str(resume.id),
                metadata={
                    "used_ocr": structured.used_ocr,
                    "skills_matched": len(structured.skills),
                    "parse_confidence": structured.parse_confidence,
                    "chunks_embedded": len(chunks),
                },
            )
            await self.session.commit()

        except UnsupportedDocumentTypeError as exc:
            await self._mark_failed(resume, str(exc))
        except Exception as exc:  # noqa: BLE001 - failure is recorded, not raised
            await self._mark_failed(resume, f"{type(exc).__name__}: {exc}")

    async def _mark_failed(self, resume: Resume, message: str) -> None:
        await self.session.rollback()
        resume.status = STATUS_FAILED
        resume.error_message = message[:_MAX_ERROR_LEN]
        await self.audit.record(
            action="resume.parse_failed",
            org_id=resume.org_id,
            entity_type="resume",
            entity_id=str(resume.id),
            metadata={"error": message[:_MAX_ERROR_LEN]},
        )
        await self.session.commit()
