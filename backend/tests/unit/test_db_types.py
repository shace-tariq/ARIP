"""Unit test for the cross-dialect EmbeddingVector column type (§7).

Full pgvector-path correctness (native `vector` column + HNSW index +
`<=>` operator) is verified against real PostgreSQL — see the M3/M4 live
E2E checks; SQLite has no pgvector, so this only exercises the JSON
fallback branch that hermetic tests rely on.
"""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import Uuid, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.types import EmbeddingVector


class _Sample(Base):
    __tablename__ = "embedding_type_test"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    embedding: Mapped[list[float]] = mapped_column(EmbeddingVector(4), nullable=False)


@pytest.mark.asyncio
async def test_embedding_vector_roundtrips_on_sqlite() -> None:
    engine = create_async_engine("sqlite+aiosqlite://")
    async with engine.begin() as conn:
        await conn.run_sync(_Sample.metadata.create_all)

    session_maker = async_sessionmaker(engine, expire_on_commit=False)
    vector = [0.1, -0.2, 0.3, 0.4]
    async with session_maker() as session:
        session.add(_Sample(embedding=vector))
        await session.commit()

    async with session_maker() as session:
        result = (await session.execute(select(_Sample))).scalar_one()
        assert result.embedding == pytest.approx(vector)

    await engine.dispose()
