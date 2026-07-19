"""Deterministic fake embedder (tests only).

Mirrors the Mock generation provider (§21): zero downloads, zero network,
deterministic, so unit/integration tests run fast and offline. Uses the
classic hashing-trick bag-of-words embedding (hash each token to a vector
index, accumulate a seeded sign, L2-normalize) — unlike a pure per-string
hash, this makes cosine similarity track vocabulary overlap, so tests can
assert that "Python backend engineer" scores closer to a Python job
description than "pastry chef" does, without loading a real model.
"""

from __future__ import annotations

import hashlib
import math
import re

_WORD_RE = re.compile(r"[a-z0-9]+")


class FakeEmbedder:
    model_name = "fake-deterministic"

    def __init__(self, dimension: int = 384) -> None:
        self.dimension = dimension

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(text) for text in texts]

    def _embed_one(self, text: str) -> list[float]:
        vector = [0.0] * self.dimension
        for word in _WORD_RE.findall(text.lower()):
            digest = hashlib.sha256(word.encode()).digest()
            index = int.from_bytes(digest[:4], "big") % self.dimension
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vector[index] += sign
        norm = math.sqrt(sum(v * v for v in vector)) or 1.0
        return [v / norm for v in vector]
