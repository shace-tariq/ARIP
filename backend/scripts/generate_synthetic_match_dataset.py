"""Generate a synthetic candidate-suitability training dataset (Milestone 4).

No labelled real-world dataset exists for this project (real matches would
require actual hiring outcomes, which this portfolio app has no access to),
so this script synthesizes one: it samples the same 7 features
`app.ml.features` defines, with realistic distributions and correlations,
then assigns a binary "suitable" label via a logistic latent-score model
plus injected noise — so the dataset is learnable but not perfectly
separable, like real hiring data would be (nobody gets 100% train accuracy
on real candidate outcomes either).

Run: python -m scripts.generate_synthetic_match_dataset
Output: datasets/ranking/synthetic_match_training_data.csv
"""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np

from app.ml.features import FEATURE_NAMES

_SEED = 42
_N_ROWS = 6000
_OUTPUT_PATH = (
    Path(__file__).resolve().parent.parent
    / "datasets"
    / "ranking"
    / "synthetic_match_training_data.csv"
)

# Latent-score weights: how much each (normalized) feature pushes toward a
# "suitable" label. Tuned empirically (see docs/ML_PIPELINE.md) so the
# resulting dataset has a roughly balanced label rate and a realistic
# (not-perfectly-separable) ROC-AUC once trained.
_WEIGHTS = {
    "embedding_similarity": 5.2,
    "skill_overlap": 4.6,
    "experience_score": 3.2,
    "education_score": 1.8,
    "certifications_norm": 1.2,
    "resume_length_norm": 0.6,
    "keyword_overlap": 2.2,
}
_BIAS = -10.1
_NOISE_STD = 0.45


def _sigmoid(z: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-z))


def generate(n_rows: int = _N_ROWS, seed: int = _SEED) -> list[dict[str, float]]:
    rng = np.random.default_rng(seed)

    embedding_similarity = rng.beta(4, 3, n_rows)
    skill_overlap = rng.beta(3, 3, n_rows)

    # Experience alignment in the real app is often exactly 1.0 (job states
    # no requirement) — mix that mass in rather than using a pure continuous
    # distribution, so the synthetic data matches what inference actually
    # produces (see MatchService._experience_alignment).
    experience_score = np.where(
        rng.random(n_rows) < 0.3, 1.0, np.clip(rng.beta(3, 2, n_rows), 0.0, 1.0)
    )

    # Education alignment only ever takes two values in this app (see
    # MatchService._education_alignment — a deliberate "unknown when
    # unverifiable" heuristic, not a continuous score).
    education_score = rng.choice([0.5, 1.0], size=n_rows, p=[0.5, 0.5])

    certifications_count = rng.poisson(1.0, n_rows).clip(0, 6)
    resume_length = rng.normal(650, 180, n_rows).clip(80, 1600)

    certifications_norm = certifications_count / 3.0
    resume_length_norm = (resume_length - 650) / 300.0

    keyword_noise = rng.normal(0, 0.12, n_rows)
    keyword_overlap = np.clip(
        0.5 * embedding_similarity + 0.3 * skill_overlap + keyword_noise, 0.0, 1.0
    )

    z = (
        _WEIGHTS["embedding_similarity"] * embedding_similarity
        + _WEIGHTS["skill_overlap"] * skill_overlap
        + _WEIGHTS["experience_score"] * experience_score
        + _WEIGHTS["education_score"] * education_score
        + _WEIGHTS["certifications_norm"] * certifications_norm
        + _WEIGHTS["resume_length_norm"] * resume_length_norm
        + _WEIGHTS["keyword_overlap"] * keyword_overlap
        + _BIAS
        + rng.normal(0, _NOISE_STD, n_rows)
    )
    probability = _sigmoid(z)
    label = (rng.random(n_rows) < probability).astype(int)

    rows = []
    for i in range(n_rows):
        row = {
            "embedding_similarity": round(float(embedding_similarity[i]), 4),
            "skill_overlap": round(float(skill_overlap[i]), 4),
            "experience_score": round(float(experience_score[i]), 4),
            "education_score": float(education_score[i]),
            "certifications_count": int(certifications_count[i]),
            "resume_length": int(resume_length[i]),
            "keyword_overlap": round(float(keyword_overlap[i]), 4),
            "suitable": int(label[i]),
        }
        rows.append(row)
    return rows


def write_csv(rows: list[dict[str, float]], path: Path = _OUTPUT_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [*FEATURE_NAMES, "suitable"]
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    rows = generate()
    write_csv(rows)
    positive_rate = sum(r["suitable"] for r in rows) / len(rows)
    print(f"Wrote {len(rows)} rows to {_OUTPUT_PATH}")
    print(f"Positive ('suitable') rate: {positive_rate:.1%}")


if __name__ == "__main__":
    main()
