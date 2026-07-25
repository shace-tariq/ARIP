"""Unit tests for the Milestone 4 suitability-model inference wrapper (§11).

Uses the real trained artifact committed under app/ml/artifacts/ — it's a
small, fixed, deterministic joblib file (see docs/ML_PIPELINE.md), so
asserting on its actual predictions is reproducible, not flaky.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import app.ml.ranking as ranking
from app.ml.features import build_features
from app.ml.ranking import (
    SuitabilityModelUnavailableError,
    predict_suitability,
    reset_suitability_model,
)


def test_predict_suitability_returns_probability_and_score() -> None:
    features = build_features(
        embedding_similarity=0.8,
        skill_overlap=0.8,
        experience_score=1.0,
        education_score=1.0,
        job_text="python backend engineer aws docker kubernetes",
        resume_text=(
            "senior python developer certified aws solutions architect "
            "docker kubernetes fastapi " * 15
        ),
    )
    prediction = predict_suitability(features)
    assert 0.0 <= prediction.probability <= 1.0
    assert prediction.suitability_score == round(prediction.probability * 100, 2)


def test_strong_profile_scores_higher_than_weak_profile() -> None:
    strong = build_features(
        embedding_similarity=0.95,
        skill_overlap=0.95,
        experience_score=1.0,
        education_score=1.0,
        job_text="python backend engineer aws docker kubernetes fastapi",
        resume_text=(
            "senior python backend engineer aws docker kubernetes fastapi "
            "certified aws solutions architect certified kubernetes administrator " * 10
        ),
    )
    weak = build_features(
        embedding_similarity=0.05,
        skill_overlap=0.0,
        experience_score=0.1,
        education_score=0.5,
        job_text="python backend engineer aws docker kubernetes fastapi",
        resume_text="pastry chef with cake decoration experience",
    )
    assert predict_suitability(strong).probability > predict_suitability(weak).probability


def test_missing_artifact_raises_clear_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    reset_suitability_model()
    monkeypatch.setattr(ranking, "_ARTIFACT_PATH", tmp_path / "does_not_exist.joblib")
    try:
        features = build_features(
            embedding_similarity=0.5,
            skill_overlap=0.5,
            experience_score=0.5,
            education_score=0.5,
            job_text="x",
            resume_text="y",
        )
        try:
            predict_suitability(features)
            raise AssertionError("expected SuitabilityModelUnavailableError")
        except SuitabilityModelUnavailableError:
            pass
    finally:
        reset_suitability_model()
