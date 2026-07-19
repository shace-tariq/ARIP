"""`parse_resume` arq task (§9, §8).

Sequence: fetch bytes from storage -> extract text (OCR fallback as needed)
-> structured/skill extraction -> persist candidate + candidate_skills ->
embed chunks (full/summary/skills) into `resume_embeddings` -> status=parsed.
Any failure sets status=failed with a truncated error message and is
retriable (a fresh upload/enqueue reruns this task; the row is reused since
`file_hash` dedup returns the same id).

Each extraction stage is a pure function (app.ml.parser); this task only
sequences them and owns the DB/storage/embedding IO, per §9 design point.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core import storage
from app.core.logging import get_logger
from app.db.session import get_sessionmaker
from app.ml.embedder import get_embedder
from app.ml.parser import SkillDictionary, StructuredResume, extract_structured, extract_text
from app.ml.parser.base import UnsupportedDocumentTypeError
from app.models.candidate import Candidate
from app.models.candidate_skill import CandidateSkill
from app.models.resume import STATUS_FAILED, STATUS_PARSED, STATUS_PARSING, Resume
from app.models.resume_embedding import CHUNK_FULL, CHUNK_SKILLS, CHUNK_SUMMARY, ResumeEmbedding
from app.repositories.audit_log import AuditLogRepository
from app.repositories.candidate import CandidateRepository
from app.repositories.resume import ResumeRepository
from app.repositories.resume_embedding import ResumeEmbeddingRepository
from app.repositories.skill import SkillRepository

logger = get_logger(__name__)

_MAX_ERROR_LEN = 1000


def _build_chunks(full_text: str, structured: StructuredResume) -> list[tuple[str, str]]:
    """Multi-granularity chunks (§7) — only the sections M2's heuristic
    extraction actually produces (no separate "experience" section yet)."""
    chunks = [(CHUNK_FULL, full_text)]
    if structured.summary:
        chunks.append((CHUNK_SUMMARY, structured.summary))
    if structured.skills:
        skills_text = ", ".join(s.canonical_name for s in structured.skills)
        chunks.append((CHUNK_SKILLS, skills_text))
    return chunks


async def parse_resume(ctx: dict[str, Any], resume_id: str) -> str:
    session_maker = get_sessionmaker()
    async with session_maker() as session:
        resumes = ResumeRepository(session)
        resume = await resumes.get_by_id_unscoped(uuid.UUID(resume_id))
        if resume is None:
            logger.warning("resume.parse.missing", resume_id=resume_id)
            return "missing"

        resume.status = STATUS_PARSING
        resume.error_message = ""
        await session.commit()

        try:
            data = await storage.get_bytes(resume.storage_key)
            extracted = extract_text(data, resume.original_filename)

            skills_repo = SkillRepository(session)
            all_skills = await skills_repo.list_all()
            skill_by_name = {s.canonical_name: s for s in all_skills}
            dictionary = SkillDictionary([(s.canonical_name, s.aliases) for s in all_skills])
            structured = extract_structured(extracted.text, dictionary, used_ocr=extracted.used_ocr)

            candidates = CandidateRepository(session)
            candidate = await candidates.get_by_resume_id(resume.id)
            if candidate is None:
                candidate = Candidate(resume_id=resume.id, org_id=resume.org_id)
                candidates.add(candidate)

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
            await session.flush()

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
            await ResumeEmbeddingRepository(session).replace_for_candidate(
                candidate.id, embedding_rows
            )

            resume.raw_text = extracted.text
            resume.status = STATUS_PARSED

            await AuditLogRepository(session).record(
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
            await session.commit()
            logger.info("resume.parse.completed", resume_id=resume_id)
            return "parsed"

        except UnsupportedDocumentTypeError as exc:
            await _mark_failed(session, resume, str(exc))
            return "failed"
        except storage.StorageObjectNotFoundError as exc:
            await _mark_failed(session, resume, str(exc))
            return "failed"
        except Exception as exc:  # noqa: BLE001 - task must not raise; retriable via re-upload
            logger.error("resume.parse.error", resume_id=resume_id, error=str(exc))
            await _mark_failed(session, resume, f"{type(exc).__name__}: {exc}")
            return "failed"


async def _mark_failed(session: AsyncSession, resume: Resume, message: str) -> None:
    await session.rollback()
    resume.status = STATUS_FAILED
    resume.error_message = message[:_MAX_ERROR_LEN]
    await AuditLogRepository(session).record(
        action="resume.parse_failed",
        org_id=resume.org_id,
        entity_type="resume",
        entity_id=str(resume.id),
        metadata={"error": message[:_MAX_ERROR_LEN]},
    )
    await session.commit()
