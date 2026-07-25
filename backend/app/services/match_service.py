"""AI resume-match service (§11, M4; extended in Milestone 3).

Computes a transparent, weighted match score — semantic similarity (§3
embeddings) + skill overlap (reusing the same `SkillDictionary` used for
resume/job parsing) + experience alignment — then asks the Generation
Engine (§21) to narrate those *already-computed* facts into a short
natural-language explanation. The LLM never invents the score or the skill
lists; it only explains numbers this service already derived, per the
"LLMs narrate facts, they don't invent them" principle (§12).

Milestone 3 added the job-wide ranking workflow (`rank_candidates_for_job`,
reusing `SearchService`'s pgvector retrieval to pick the candidate pool
before running the same `compute_match` scoring on each) plus four more
output fields — education alignment, strengths, weaknesses, a hiring
recommendation, and a confidence score. All four are still plain
deterministic heuristics over facts already computed here (education/years
data availability, matched/missing skills, score thresholds), exactly like
`_experience_alignment` below — no model training, no LLM involved in
producing them. This was a deliberate scope boundary at the time: it
satisfied "produce these fields" without pretending a trained classifier
existed where none did.

Milestone 4 removes that boundary: `compute_match` now also builds the
Milestone-4 feature vector (`app.ml.features.build_features`) and calls the
trained scikit-learn/XGBoost suitability model (`app.ml.ranking
.predict_suitability`) for a genuine model-predicted `ml_probability` /
`ml_suitability_score`, and `rank_candidates_for_job` sorts by that
probability — see docs/ML_PIPELINE.md for the full training pipeline,
dataset, and model comparison this is built on.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import NotFoundError
from app.core.logging import get_logger
from app.ml.embedder.base import cosine_similarity
from app.ml.explain import get_model_info
from app.ml.features import build_features
from app.ml.generation import GenerationRequest, Message, get_generation_engine
from app.ml.parser import SkillDictionary, guess_years_experience
from app.ml.ranking import predict_suitability
from app.models.candidate import Candidate
from app.models.job_embedding import CHUNK_FULL as JOB_CHUNK_FULL
from app.models.match_result import MatchResult
from app.models.resume_embedding import CHUNK_FULL as RESUME_CHUNK_FULL
from app.repositories.candidate import CandidateRepository
from app.repositories.job import JobRepository
from app.repositories.match_result import MatchResultRepository
from app.repositories.skill import SkillRepository
from app.services.search_service import SearchService

logger = get_logger(__name__)


@dataclass(frozen=True)
class RankedMatch:
    match: MatchResult
    candidate: Candidate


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
        education_score = _education_alignment(job.education)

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

        strengths = _strengths(
            matched_skills=matched_skills,
            semantic_score=semantic_score,
            experience_score=experience_score,
            education_score=education_score,
            candidate_years=candidate_years,
            required_years=required_years,
            job_education=job.education,
        )
        weaknesses = _weaknesses(
            missing_skills=missing_skills,
            experience_score=experience_score,
            education_score=education_score,
            candidate_years=candidate_years,
            required_years=required_years,
            job_education=job.education,
        )
        hiring_recommendation = _hiring_recommendation(overall_score)
        confidence_score = _confidence_score(
            candidate_years=candidate_years,
            required_years=required_years,
            job_skill_names=job_skill_names,
            parse_confidence=candidate.parse_confidence,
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

        ml_features = build_features(
            embedding_similarity=semantic_score,
            skill_overlap=skill_score,
            experience_score=experience_score,
            education_score=education_score,
            job_text=job.raw_text,
            resume_text=candidate.resume.raw_text,
        )
        ml_prediction = predict_suitability(ml_features)

        existing = await self.matches.get(job_id, candidate_id)
        match = existing or MatchResult(org_id=org_id, job_id=job_id, candidate_id=candidate_id)
        match.overall_score = round(overall_score, 4)
        match.semantic_score = round(semantic_score, 4)
        match.skill_score = round(skill_score, 4)
        match.experience_score = round(experience_score, 4)
        match.education_score = round(education_score, 4)
        match.matched_skills = matched_skills
        match.missing_skills = missing_skills
        match.candidate_years = candidate_years
        match.required_years = required_years
        match.strengths = strengths
        match.weaknesses = weaknesses
        match.hiring_recommendation = hiring_recommendation
        match.confidence_score = round(confidence_score, 4)
        match.explanation = explanation
        match.explanation_model = model_used
        match.ml_probability = ml_prediction.probability
        match.ml_suitability_score = ml_prediction.suitability_score
        match.ml_model_version = get_model_info().algorithm

        if existing is None:
            self.matches.add(match)
        await self.session.commit()
        return match

    async def rank_candidates_for_job(
        self, *, org_id: uuid.UUID, job_id: uuid.UUID, limit: int
    ) -> list[RankedMatch] | None:
        """The Milestone 3 workflow (extended in Milestone 4): retrieve the
        job, reuse `SearchService`'s pgvector similarity search to pick the
        top-`limit` candidate pool, then run the same `compute_match`
        scoring (semantic + skill + experience + education, explanation,
        strengths/weaknesses, recommendation, confidence, and now the
        trained suitability model's probability) on each. Final ranking is
        by the ML model's predicted probability — this is the "integrate
        predictions into the AI ranking" step; `overall_score` and every
        other transparent sub-score are still computed and returned
        unchanged, so nothing is hidden behind the model's prediction.
        Returns `None` if the job doesn't exist (caller maps that to 404);
        raises `JobNotEmbeddedError` if the job has no embedding yet
        (shouldn't happen — jobs are embedded atomically on create/update).
        """
        ranked_candidates = await SearchService(self.session).search_by_job(
            org_id=org_id, job_id=job_id, limit=limit
        )
        if ranked_candidates is None:
            return None

        results = [
            RankedMatch(
                match=await self.compute_match(
                    org_id=org_id, job_id=job_id, candidate_id=ranked.candidate.id
                ),
                candidate=ranked.candidate,
            )
            for ranked in ranked_candidates
        ]
        results.sort(key=lambda r: r.match.ml_probability, reverse=True)
        return results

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


def _education_alignment(job_education: str) -> float:
    """Neutral-when-unknown, not a real check: the resume parser (§9) is
    heuristic/regex-based and does not extract a structured education field
    from candidates (see docs/adr and the parser module) — implementing
    that is out of scope here ("do not implement machine learning yet").
    Rather than fabricate a match against data that doesn't exist, this
    returns 1.0 when the job states no education requirement (nothing to
    satisfy) and 0.5 — the same "unknown" treatment `_experience_alignment`
    already uses when a fact isn't available — when one is stated but there
    is no candidate education data to check it against.
    """
    return 1.0 if not job_education else 0.5


def _hiring_recommendation(overall_score: float) -> str:
    """A transparent threshold mapping over the already-computed overall
    score — not a trained classifier, consistent with §11's "transparent
    weighted fusion, not a black box" principle for the score itself."""
    if overall_score >= 0.75:
        return "Strongly Recommend"
    if overall_score >= 0.55:
        return "Recommend"
    if overall_score >= 0.35:
        return "Consider with Reservations"
    return "Not Recommended"


def _confidence_score(
    *,
    candidate_years: int | None,
    required_years: int | None,
    job_skill_names: set[str],
    parse_confidence: float,
) -> float:
    """How much of the underlying data this match is actually based on —
    deliberately separate from `overall_score` itself: two candidates can
    have the same overall score with very different amounts of real
    evidence behind it (e.g. years-of-experience unknown vs. known)."""
    confidence = 1.0
    if required_years is not None and candidate_years is None:
        confidence -= 0.25
    if not job_skill_names:
        confidence -= 0.15
    if parse_confidence < 0.5:
        confidence -= 0.25
    return max(0.0, min(1.0, confidence))


def _strengths(
    *,
    matched_skills: list[str],
    semantic_score: float,
    experience_score: float,
    education_score: float,
    candidate_years: int | None,
    required_years: int | None,
    job_education: str,
) -> list[str]:
    strengths: list[str] = []
    if matched_skills:
        strengths.append(f"Matches required skills: {', '.join(matched_skills)}")
    if required_years is not None and candidate_years is not None and experience_score >= 1.0:
        strengths.append(f"Meets required experience ({candidate_years} vs {required_years} years)")
    if semantic_score >= 0.5:
        strengths.append("Strong overall alignment between resume and job description")
    if job_education and education_score >= 1.0:
        strengths.append(f"No specific education requirement beyond: {job_education}")
    if not strengths:
        strengths.append("No strong differentiators identified from the available data")
    return strengths


def _weaknesses(
    *,
    missing_skills: list[str],
    experience_score: float,
    education_score: float,
    candidate_years: int | None,
    required_years: int | None,
    job_education: str,
) -> list[str]:
    weaknesses: list[str] = []
    if missing_skills:
        weaknesses.append(f"Missing skills: {', '.join(missing_skills)}")
    if required_years is not None and experience_score < 1.0:
        years_text = candidate_years if candidate_years is not None else "unknown"
        weaknesses.append(f"Experience below requirement ({years_text} vs {required_years} years)")
    if job_education and education_score < 1.0:
        weaknesses.append(
            f"Candidate education is not verifiable against the stated requirement "
            f"({job_education})"
        )
    if not weaknesses:
        weaknesses.append("No significant gaps identified from the available data")
    return weaknesses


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
