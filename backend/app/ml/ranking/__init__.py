"""Ranking + reranking abstractions (§11) — Milestone 4.

Loads the trained candidate-suitability model
(`scripts/train_suitability_model.py`'s joblib artifact) as a lazy,
process-wide singleton — the same pattern as every other expensive/
environment-dependent resource in this codebase (`get_settings`,
`get_embedder`, `get_generation_engine`). `predict_suitability` is the only
entry point `MatchService` needs; it never touches model internals
directly, so swapping the underlying algorithm (by re-running the training
script) requires no caller changes.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import joblib

from app.ml.features import SuitabilityFeatures

_ARTIFACT_PATH = Path(__file__).resolve().parent.parent / "artifacts" / "suitability_model.joblib"
_model: Any | None = None
_model_loaded = False


class SuitabilityModelUnavailableError(RuntimeError):
    """Raised when the trained model artifact hasn't been generated yet."""


@dataclass(frozen=True)
class SuitabilityPrediction:
    probability: float  # P(suitable), in [0, 1] — the model's raw output
    suitability_score: float  # the same value on a friendlier 0-100 scale


def _load_model() -> Any:
    global _model, _model_loaded
    if not _model_loaded:
        if _ARTIFACT_PATH.exists():
            _model = joblib.load(_ARTIFACT_PATH)
        _model_loaded = True
    if _model is None:
        raise SuitabilityModelUnavailableError(
            f"No trained model artifact at {_ARTIFACT_PATH} — run "
            "`python -m scripts.generate_synthetic_match_dataset` then "
            "`python -m scripts.train_suitability_model` (see docs/ML_PIPELINE.md)."
        )
    return _model


def predict_suitability(features: SuitabilityFeatures) -> SuitabilityPrediction:
    model = _load_model()
    # The model was fit on a pandas DataFrame (named columns) but inference
    # passes a plain vector in the same FEATURE_NAMES order — sklearn warns
    # about the missing names even though the values line up correctly.
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", category=UserWarning, module="sklearn")
        probability = float(model.predict_proba([features.to_vector()])[0][1])
    return SuitabilityPrediction(
        probability=round(probability, 4), suitability_score=round(probability * 100, 2)
    )


def reset_suitability_model() -> None:
    """Clear the cached singleton (tests only, mirrors reset_embedder)."""
    global _model, _model_loaded
    _model = None
    _model_loaded = False


__all__ = [
    "SuitabilityModelUnavailableError",
    "SuitabilityPrediction",
    "predict_suitability",
    "reset_suitability_model",
]
