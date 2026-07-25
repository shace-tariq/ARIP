"""Candidate-suitability feature vectorizer (§23, Milestone 4).

Defines the exact 7-feature contract shared by:
- `scripts/generate_synthetic_match_dataset.py` (synthesizes training rows)
- `scripts/train_suitability_model.py` (trains against those rows)
- `app.ml.ranking` (featurizes a real job/candidate pair at inference time)

`FEATURE_NAMES` order is load-bearing: the trained model's coefficients/
feature_importances_ are positional, so training and inference must build
the feature vector in exactly this order. Two features
(`certifications_count`, `keyword_overlap`) aren't produced anywhere else
in the app, so their heuristics live here; the other five are the scores
`MatchService.compute_match` (§11) already computes — this module doesn't
recompute them, it just assembles them into the vector the model expects.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

FEATURE_NAMES: list[str] = [
    "embedding_similarity",
    "skill_overlap",
    "experience_score",
    "education_score",
    "certifications_count",
    "resume_length",
    "keyword_overlap",
]

_WORD_RE = re.compile(r"[a-z0-9]+")
_CERTIFICATION_RE = re.compile(r"\bcertifi(?:ed|cate|cation)s?\b", re.IGNORECASE)

# Deliberately short and hand-picked (not a full stopword corpus/NLTK
# dependency) — enough to keep the Jaccard keyword-overlap heuristic from
# being dominated by function words, consistent with the rest of the parser
# module's "simple regex/heuristic, not NLP tooling" style (§9).
_STOPWORDS = frozenset(
    [
        "a",
        "an",
        "the",
        "and",
        "or",
        "but",
        "if",
        "of",
        "to",
        "in",
        "on",
        "for",
        "with",
        "at",
        "by",
        "from",
        "as",
        "is",
        "are",
        "was",
        "were",
        "be",
        "been",
        "being",
        "this",
        "that",
        "these",
        "those",
        "it",
        "its",
        "their",
        "our",
        "your",
        "you",
        "we",
        "they",
        "he",
        "she",
        "i",
        "not",
        "no",
        "do",
        "does",
        "did",
        "will",
        "would",
        "can",
        "could",
        "should",
        "may",
        "might",
        "have",
        "has",
        "had",
    ]
)


@dataclass(frozen=True)
class SuitabilityFeatures:
    embedding_similarity: float
    skill_overlap: float
    experience_score: float
    education_score: float
    certifications_count: int
    resume_length: int
    keyword_overlap: float

    def to_vector(self) -> list[float]:
        return [
            self.embedding_similarity,
            self.skill_overlap,
            self.experience_score,
            self.education_score,
            float(self.certifications_count),
            float(self.resume_length),
            self.keyword_overlap,
        ]


def count_certifications(text: str) -> int:
    """Heuristic count of certification mentions — the resume parser (§9)
    has no structured certifications field, so this scans the raw text for
    "certified"/"certificate"/"certification"-style mentions, the same
    regex-over-raw-text approach `guess_years_experience` already uses."""
    return len(_CERTIFICATION_RE.findall(text or ""))


def resume_length_words(text: str) -> int:
    return len(_WORD_RE.findall(text or ""))


def keyword_overlap(job_text: str, resume_text: str) -> float:
    """Jaccard similarity of non-stopword tokens — a general lexical-overlap
    signal distinct from `skill_overlap` (which only counts curated
    dictionary skills); this catches domain terms that aren't in the
    skills dictionary at all."""
    job_words = {w for w in _WORD_RE.findall((job_text or "").lower()) if w not in _STOPWORDS}
    resume_words = {w for w in _WORD_RE.findall((resume_text or "").lower()) if w not in _STOPWORDS}
    if not job_words or not resume_words:
        return 0.0
    union = job_words | resume_words
    return len(job_words & resume_words) / len(union) if union else 0.0


def build_features(
    *,
    embedding_similarity: float,
    skill_overlap: float,
    experience_score: float,
    education_score: float,
    job_text: str,
    resume_text: str,
) -> SuitabilityFeatures:
    """Assemble the full feature set for one job/candidate pair. The first
    four arguments are scores `MatchService.compute_match` already computed
    (semantic similarity, skill-dictionary overlap ratio, experience and
    education alignment); `job_text`/`resume_text` are the raw texts used
    to derive the two features this module is solely responsible for."""
    return SuitabilityFeatures(
        embedding_similarity=embedding_similarity,
        skill_overlap=skill_overlap,
        experience_score=experience_score,
        education_score=education_score,
        certifications_count=count_certifications(resume_text),
        resume_length=resume_length_words(resume_text),
        keyword_overlap=keyword_overlap(job_text, resume_text),
    )
