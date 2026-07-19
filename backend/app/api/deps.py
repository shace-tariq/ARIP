"""Shared API dependencies (§4, §14).

Provides the DB session, the Generation Engine, the request client context,
the authenticated `current_user`, and an RBAC permission guard.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Awaitable, Callable

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AuthenticationError, PermissionDeniedError
from app.core.queue import JobQueue, get_arq_pool
from app.core.security import TokenError, decode_access_token
from app.db.session import get_sessionmaker
from app.ml.generation import GenerationEngine
from app.ml.generation import get_generation_engine as _get_generation_engine
from app.models.user import User
from app.repositories.user import UserRepository
from app.services.auth_service import ClientContext

_bearer = HTTPBearer(auto_error=False)


async def get_db() -> AsyncIterator[AsyncSession]:
    """Yield a request-scoped async session."""
    async with get_sessionmaker()() as session:
        yield session


def get_generation_engine() -> GenerationEngine:
    """Process-wide GenerationEngine (shared with app.services.match_service)."""
    return _get_generation_engine()


async def get_queue() -> JobQueue:
    """arq job queue, overridden with a fake in hermetic tests."""
    return await get_arq_pool()


def get_client_context(request: Request) -> ClientContext:
    return ClientContext(
        ip_address=request.client.host if request.client else "",
        user_agent=request.headers.get("user-agent", ""),
    )


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    session: AsyncSession = Depends(get_db),
) -> User:
    if credentials is None:
        raise AuthenticationError("Missing authentication token.")
    try:
        payload = decode_access_token(credentials.credentials)
    except TokenError as exc:
        raise AuthenticationError("Invalid or expired token.") from exc

    try:
        user_id = uuid.UUID(payload["sub"])
    except (KeyError, ValueError) as exc:
        raise AuthenticationError("Malformed token.") from exc

    user = await UserRepository(session).get_by_id(user_id)
    if user is None or not user.is_active:
        raise AuthenticationError("Account is inactive or does not exist.")
    return user


def require_permissions(*codes: str) -> Callable[[User], Awaitable[User]]:
    """Dependency factory enforcing that the user holds all given permissions."""

    async def _guard(user: User = Depends(get_current_user)) -> User:
        if not set(codes).issubset(user.permission_codes):
            raise PermissionDeniedError("Insufficient permissions.")
        return user

    return _guard
