"""Declarative base for ORM models (§4, §6).

The `Base` exists so Alembic and future models share one metadata object.
No concrete models are declared in M0.
"""

from __future__ import annotations

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Shared declarative base. Models (added later) inherit from this."""
