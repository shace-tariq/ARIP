"""Unit tests for the Milestone 4 feature vectorizer (§23)."""

from __future__ import annotations

from app.ml.features import (
    FEATURE_NAMES,
    build_features,
    count_certifications,
    keyword_overlap,
    resume_length_words,
)


def test_feature_names_match_vector_order() -> None:
    features = build_features(
        embedding_similarity=0.5,
        skill_overlap=0.5,
        experience_score=0.5,
        education_score=0.5,
        job_text="python engineer",
        resume_text="python developer",
    )
    vector = features.to_vector()
    assert len(vector) == len(FEATURE_NAMES) == 7


def test_count_certifications_matches_common_phrasing() -> None:
    text = "AWS Certified Solutions Architect. PMP certification. Certificate in Data Science."
    assert count_certifications(text) == 3


def test_count_certifications_is_zero_when_absent() -> None:
    assert count_certifications("Senior backend engineer with Python experience.") == 0


def test_resume_length_words_counts_tokens() -> None:
    assert resume_length_words("one two three") == 3
    assert resume_length_words("") == 0


def test_keyword_overlap_identical_texts_is_high() -> None:
    text = "python backend engineer aws docker kubernetes"
    assert keyword_overlap(text, text) == 1.0


def test_keyword_overlap_disjoint_texts_is_zero() -> None:
    assert keyword_overlap("python backend engineer", "pastry chef baker") == 0.0


def test_keyword_overlap_ignores_stopwords() -> None:
    # Shares only stopwords -> should not count as overlap.
    assert keyword_overlap("the and or of to", "the and or of to") == 0.0


def test_keyword_overlap_empty_text_is_zero() -> None:
    assert keyword_overlap("", "python engineer") == 0.0
    assert keyword_overlap("python engineer", "") == 0.0
