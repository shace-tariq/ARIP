"""Model Registry (§22): model identity, versions, lifecycle.

Deliberately not implemented. The ML-portfolio scope prioritizes the
embedding/search/matching pipeline over registry infrastructure; each
embedding row instead carries `model_version` directly (§7) — still
versioned, just without the extra CRUD layer. See app.ml.embedder's
module docstring for the full rationale.
"""
