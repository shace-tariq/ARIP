"""Unit tests for the Milestone 4 model-info/explainability module (§11)."""

from __future__ import annotations

from pathlib import Path

import pytest

import app.ml.explain as explain
from app.ml.explain import ModelMetadataUnavailableError, get_model_info, reset_model_info
from app.ml.features import FEATURE_NAMES


def test_get_model_info_reports_a_valid_algorithm() -> None:
    info = get_model_info()
    assert info.algorithm in {"logistic_regression", "random_forest", "xgboost"}


def test_get_model_info_has_metrics_for_all_three_candidates() -> None:
    info = get_model_info()
    assert set(info.candidate_metrics) == {"logistic_regression", "random_forest", "xgboost"}
    for metrics in info.candidate_metrics.values():
        for key in ("accuracy", "precision", "recall", "f1", "roc_auc"):
            assert 0.0 <= metrics[key] <= 1.0


def test_feature_importance_covers_every_feature() -> None:
    info = get_model_info()
    assert set(info.feature_importance) == set(FEATURE_NAMES)


def test_feature_importance_sums_close_to_one() -> None:
    info = get_model_info()
    total = sum(info.feature_importance.values())
    assert 0.95 <= total <= 1.05


def test_missing_metadata_raises_clear_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    reset_model_info()
    monkeypatch.setattr(explain, "_METADATA_PATH", tmp_path / "does_not_exist.json")
    try:
        try:
            get_model_info()
            raise AssertionError("expected ModelMetadataUnavailableError")
        except ModelMetadataUnavailableError:
            pass
    finally:
        reset_model_info()
