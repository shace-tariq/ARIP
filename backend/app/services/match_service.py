"""AI resume-match service (§11, M4).

Computes a transparent, weighted match score — semantic similarity (§3
embeddings) + skill overlap (reusing the same `SkillDictionary` used for
resume/job parsing) + experience alignment — then asks the Generation
Engine (§21) to narrate those *already-computed* facts into a short
natural-language explanation. The LLM never invents the score or the skill
lists; it only explains numbers this service already derived, per the
"LLMs narrate facts, they don't invent them" principle (§12).
"""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import NotFoundError
from app.core.logging import get_logger
from app.ml.embedder.base import cosine_similarity
from app.ml.generation import GenerationRequest, Message, get_generation_engine
from app.ml.parser import SkillDictionary, guess_years_experience
from app.models.job_embedding import CHUNK_FULL as JOB_CHUNK_FULL
from app.models.match_result import MatchResult
from app.models.resume_embedding import CHUNK_FULL as RESUME_CHUNK_FULL
from app.repositories.candidate import CandidateRepository
from app.repositories.job import JobRepository
from app.repositories.match_result import MatchResultRepository
from app.repositories.skill import SkillRepository

logger = get_logger(__name__)


class MatchService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.jobs = JobRepository(session)
        self.candidates = CandidateRepository(session)
        self.matches = MatchResultRepository(session)
        self.skills = SkillRepository(session)

    async def compute_match(
        self, *, org_id: uuid.UUID, job_id: uuid.UUID, candidate_id: uuid.UUID
    ) -> MatchResult:
        job = await self.jobs.get_by_id(org_id, job_id)
        candidate = await self.candidates.get_by_id(org_id, candidate_id)
        if job is None or candidate is None:
            raise NotFoundError("Job or candidate not found.")

        job_vector = next(
            (e.embedding for e in job.embeddings if e.chunk_type == JOB_CHUNK_FULL), None
        )
        candidate_vector = next(
            (e.embedding for e in candidate.embeddings if e.chunk_type == RESUME_CHUNK_FULL), None
        )
        if job_vector is None or candidate_vector is None:
            raise NotFoundError("Job or candidate has not finished embedding yet.")

        semantic_score = max(0.0, cosine_similarity(job_vector, candidate_vector))

        all_skills = await self.skills.list_all()
        dictionary = SkillDictionary([(s.canonical_name, s.aliases) for s in all_skills])
        job_skill_names = {m.canonical_name for m in dictionary.match(job.raw_text)}
        candidate_skill_names = {cs.skill.canonical_name for cs in candidate.skills}

        matched_skills = sorted(job_skill_names & candidate_skill_names)
        missing_skills = sorted(job_skill_names - candidate_skill_names)
        skill_score = len(matched_skills) / len(job_skill_names) if job_skill_names else 1.0

        required_years = guess_years_experience(job.raw_text)
        candidate_years = candidate.years_experience
        experience_score = _experience_alignment(candidate_years, required_years)

        settings = get_settings()
        overall_score = max(
            0.0,
            min(
                1.0,
                settings.match_semantic_weight * semantic_score
                + settings.match_skill_weight * skill_score
                + settings.match_experience_weight * experience_score,
            ),
        )

        explanation, model_used = await self._explain(
            job_title=job.title,
            candidate_name=candidate.full_name or "This candidate",
            overall_score=overall_score,
            semantic_score=semantic_score,
            matched_skills=matched_skills,
            missing_skills=missing_skills,
            candidate_years=candidate_years,
            required_years=required_years,
        )

        existing = await self.matches.get(job_id, candidate_id)
        match = existing or MatchResult(org_id=org_id, job_id=job_id, candidate_id=candidate_id)
        match.overall_score = round(overall_score, 4)
        match.semantic_score = round(semantic_score, 4)
        match.skill_score = round(skill_score, 4)
        match.experience_score = round(experience_score, 4)
        match.matched_skills = matched_skills
        match.missing_skills = missing_skills
        match.candidate_years = candidate_years
        match.required_years = required_years
        match.explanation = explanation
        match.explanation_model = model_used

        if existing is None:
            self.matches.add(match)
        await self.session.commit()
        return match

    async def _explain(
        self,
        *,
        job_title: str,
        candidate_name: str,
        overall_score: float,
        semantic_score: float,
        matched_skills: list[str],
        missing_skills: list[str],
        candidate_years: int | None,
        required_years: int | None,
    ) -> tuple[str, str]:
        engine = get_generation_engine()
        candidate_years_text = candidate_years if candidate_years is not None else "unknown"
        required_years_text = required_years if required_years is not None else "not specified"
        prompt = (
            f"You are a recruiting assistant. Write a concise (2-3 sentence) "
            f"explanation of why {candidate_name} is or isn't a good match for "
            f"the '{job_title}' role, using ONLY the facts below — do not invent "
            f"skills, scores, or experience not listed here.\n\n"
            f"Overall match score: {overall_score:.0%}\n"
            f"Semantic resume/job similarity: {semantic_score:.0%}\n"
            f"Matched skills: {', '.join(matched_skills) or 'none'}\n"
            f"Missing skills: {', '.join(missing_skills) or 'none'}\n"
            f"Candidate experience: {candidate_years_text} years\n"
            f"Required experience: {required_years_text} years\n"
        )
        try:
            result = await engine.generate(
                GenerationRequest(messages=[Message(role="user", content=prompt)], max_tokens=200)
            )
            return result.text, result.model
        except Exception as exc:  # noqa: BLE001 - explanation is best-effort, never blocks the match
            logger.warning("match.explanation_failed", error=str(exc))
            return _fallback_explanation(matched_skills, missing_skills), "unavailable"


def _experience_alignment(candidate_years: int | None, required_years: int | None) -> float:
    if required_years is None:
        return 1.0
    if candidate_years is None:
        return 0.5
    if required_years <= 0:
        return 1.0
    return max(0.0, min(1.0, candidate_years / required_years))


def _fallback_explanation(matched_skills: list[str], missing_skills: list[str]) -> str:
    parts = []
    if matched_skills:
        parts.append(f"matches on {', '.join(matched_skills)}")
    if missing_skills:
        parts.append(f"is missing {', '.join(missing_skills)}")
    return (
        ("Automated summary: candidate " + "; ".join(parts) + ".")
        if parts
        else ("Automated summary: no skill overlap data available.")
    )
