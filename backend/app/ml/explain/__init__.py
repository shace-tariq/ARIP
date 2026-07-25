"""Explainability (§11) — Milestone 4.

Reads the metadata JSON `scripts/train_suitability_model.py` writes
alongside the trained model: global feature importances and the full
per-algorithm metric comparison (Logistic Regression vs. Random Forest vs.
XGBoost), computed once at training time. Per-prediction explanations
(e.g. SHAP values) were judged out of scope for this milestone — see
docs/ML_PIPELINE.md for the rationale; global feature importance is what
"Display... feature importance" asks for.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_METADATA_PATH = (
    Path(__file__).resolve().parent.parent / "artifacts" / "suitability_model_metadata.json"
)
_metadata: dict[str, Any] | None = None
_metadata_loaded = False


class ModelMetadataUnavailableError(RuntimeError):
    """Raised when the trained model's metadata hasn't been generated yet."""


@dataclass(frozen=True)
class ModelInfo:
    algorithm: str
    feature_names: list[str]
    feature_importance: dict[str, float]
    candidate_metrics: dict[str, dict[str, float]]
    dataset_size: int
    train_size: int
    test_size: int
    positive_rate: float
    trained_at: str


def _load_metadata() -> dict[str, Any]:
    global _metadata, _metadata_loaded
    if not _metadata_loaded:
        if _METADATA_PATH.exists():
            _metadata = json.loads(_METADATA_PATH.read_text(encoding="utf-8"))
        _metadata_loaded = True
    if _metadata is None:
        raise ModelMetadataUnavailableError(
            f"No trained model metadata at {_METADATA_PATH} — run "
            "`python -m scripts.generate_synthetic_match_dataset` then "
            "`python -m scripts.train_suitability_model` (see docs/ML_PIPELINE.md)."
        )
    return _metadata


def get_model_info() -> ModelInfo:
    metadata = _load_metadata()
    return ModelInfo(
        algorithm=metadata["algorithm"],
        feature_names=metadata["feature_names"],
        feature_importance=metadata["feature_importance"],
        candidate_metrics=metadata["candidate_metrics"],
        dataset_size=metadata["dataset_size"],
        train_size=metadata["train_size"],
        test_size=metadata["test_size"],
        positive_rate=metadata["positive_rate"],
        trained_at=metadata["trained_at"],
    )


def reset_model_info() -> None:
    """Clear the cached singleton (tests only)."""
    global _metadata, _metadata_loaded
    _metadata = None
    _metadata_loaded = False


__all__ = [
    "ModelInfo",
    "ModelMetadataUnavailableError",
    "get_model_info",
    "reset_model_info",
]
