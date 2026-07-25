"""Feature Store (§23) — Milestone 4.

Not a materialized/persisted feature store table (that infrastructure was
deliberately skipped, same rationale as app.ml.registry) — just the shared
feature-vectorizer contract (`FEATURE_NAMES`, `build_features`) used by both
the offline training scripts and the online inference path in
`app.ml.ranking`, so the two can never silently drift apart.
"""

from app.ml.features.vectorizer import (
    FEATURE_NAMES,
    SuitabilityFeatures,
    build_features,
    count_certifications,
    keyword_overlap,
    resume_length_words,
)

__all__ = [
    "FEATURE_NAMES",
    "SuitabilityFeatures",
    "build_features",
    "count_certifications",
    "keyword_overlap",
    "resume_length_words",
]
