"""Cross-dialect embedding column type (§7).

On PostgreSQL this is a native `pgvector` column — HNSW-indexable, and
`.cosine_distance()` compiles to the real `<=>` operator. On any other
dialect (SQLite, used only by `Base.metadata.create_all` in hermetic
tests — Alembic migrations always target real Postgres, never SQLite) it
falls back to JSON storage of a plain float list. Same portability
technique already used for `skills.aliases` and `candidate.structured`.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import JSON
from sqlalchemy.engine import Dialect
from sqlalchemy.types import TypeDecorator


class EmbeddingVector(TypeDecorator[list[float]]):
    impl = JSON
    cache_ok = True

    def __init__(self, dimension: int, *args: Any, **kwargs: Any) -> None:
        self.dimension = dimension
        super().__init__(*args, **kwargs)

    def load_dialect_impl(self, dialect: Dialect) -> Any:
        if dialect.name == "postgresql":
            from pgvector.sqlalchemy import Vector

            return dialect.type_descriptor(Vector(self.dimension))
        return dialect.type_descriptor(JSON())

    def process_bind_param(self, value: list[float] | None, dialect: Dialect) -> Any:
        if value is None:
            return None
        return value if dialect.name == "postgresql" else list(value)

    def process_result_value(self, value: Any, dialect: Dialect) -> list[float] | None:
        if value is None:
            return None
        return list(value)
