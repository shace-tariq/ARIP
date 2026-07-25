"""Train and compare candidate-suitability models (Milestone 4).

Loads the synthetic dataset (scripts/generate_synthetic_match_dataset.py),
trains three algorithms — Logistic Regression, Random Forest, XGBoost — on
an identical train/test split, evaluates each on accuracy/precision/recall/
F1/ROC-AUC, and saves the best one (by ROC-AUC — threshold-independent, the
right choice when the deployed model's own operating threshold isn't fixed
yet) via joblib, alongside a metadata JSON documenting every model's
metrics and the winner's feature importances.

Run: python -m scripts.train_suitability_model
Outputs:
  app/ml/artifacts/suitability_model.joblib
  app/ml/artifacts/suitability_model_metadata.json
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

from app.ml.features import FEATURE_NAMES

_DATASET_PATH = (
    Path(__file__).resolve().parent.parent
    / "datasets"
    / "ranking"
    / "synthetic_match_training_data.csv"
)
_ARTIFACT_DIR = Path(__file__).resolve().parent.parent / "app" / "ml" / "artifacts"
_MODEL_PATH = _ARTIFACT_DIR / "suitability_model.joblib"
_METADATA_PATH = _ARTIFACT_DIR / "suitability_model_metadata.json"
_LABEL_COLUMN = "suitable"
_RANDOM_STATE = 42


def _build_candidates() -> dict[str, Any]:
    return {
        "logistic_regression": Pipeline(
            [
                ("scaler", StandardScaler()),
                (
                    "clf",
                    LogisticRegression(max_iter=1000, random_state=_RANDOM_STATE),
                ),
            ]
        ),
        "random_forest": RandomForestClassifier(
            n_estimators=300,
            max_depth=8,
            min_samples_leaf=5,
            random_state=_RANDOM_STATE,
        ),
        "xgboost": XGBClassifier(
            n_estimators=300,
            max_depth=4,
            learning_rate=0.08,
            subsample=0.9,
            colsample_bytree=0.9,
            eval_metric="logloss",
            random_state=_RANDOM_STATE,
        ),
    }


def _evaluate(model: Any, x_test: pd.DataFrame, y_test: pd.Series) -> dict[str, float]:
    y_pred = model.predict(x_test)
    y_proba = model.predict_proba(x_test)[:, 1]
    return {
        "accuracy": round(float(accuracy_score(y_test, y_pred)), 4),
        "precision": round(float(precision_score(y_test, y_pred)), 4),
        "recall": round(float(recall_score(y_test, y_pred)), 4),
        "f1": round(float(f1_score(y_test, y_pred)), 4),
        "roc_auc": round(float(roc_auc_score(y_test, y_proba)), 4),
    }


def _feature_importance(model: Any) -> dict[str, float]:
    """Extract a normalized, positive, sums-to-1 importance per feature —
    LogisticRegression exposes signed coefficients (magnitude = importance
    here, since direction is a separate, already-explainable fact),
    RandomForest/XGBoost expose feature_importances_ directly."""
    if isinstance(model, Pipeline):
        raw = np.abs(model.named_steps["clf"].coef_[0])
    else:
        raw = np.asarray(model.feature_importances_, dtype=float)
    total = raw.sum()
    normalized = raw / total if total > 0 else raw
    return dict(zip(FEATURE_NAMES, (round(float(v), 4) for v in normalized), strict=True))


def main() -> None:
    if not _DATASET_PATH.exists():
        raise SystemExit(
            f"{_DATASET_PATH} not found — run "
            "`python -m scripts.generate_synthetic_match_dataset` first."
        )

    df = pd.read_csv(_DATASET_PATH)
    x = df[FEATURE_NAMES]
    y = df[_LABEL_COLUMN]

    x_train, x_test, y_train, y_test = train_test_split(
        x, y, test_size=0.2, random_state=_RANDOM_STATE, stratify=y
    )

    results: dict[str, dict[str, float]] = {}
    fitted: dict[str, Any] = {}
    for name, model in _build_candidates().items():
        model.fit(x_train, y_train)
        fitted[name] = model
        results[name] = _evaluate(model, x_test, y_test)
        print(f"{name}: {results[name]}")

    best_name = max(results, key=lambda name: results[name]["roc_auc"])
    best_model = fitted[best_name]
    print(f"\nBest model (by ROC-AUC): {best_name}")

    _ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(best_model, _MODEL_PATH)

    metadata = {
        "algorithm": best_name,
        "feature_names": FEATURE_NAMES,
        "label_column": _LABEL_COLUMN,
        "trained_at": datetime.now(UTC).isoformat(),
        "dataset_path": _DATASET_PATH.relative_to(_DATASET_PATH.resolve().parents[2]).as_posix(),
        "dataset_size": len(df),
        "train_size": len(x_train),
        "test_size": len(x_test),
        "positive_rate": round(float(y.mean()), 4),
        "candidate_metrics": results,
        "feature_importance": _feature_importance(best_model),
    }
    _METADATA_PATH.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    print(f"Saved model to {_MODEL_PATH}")
    print(f"Saved metadata to {_METADATA_PATH}")


if __name__ == "__main__":
    main()
