"""Security primitives (§13, §14).

* Password hashing — Argon2id via argon2-cffi.
* Access tokens   — short-lived JWTs (HS256) carrying identity + authz claims.
* Refresh tokens  — high-entropy opaque strings; only a SHA-256 hash is
                    persisted (the raw value lives solely in the httpOnly
                    cookie). SHA-256 is appropriate here because the token is
                    already 48 random bytes, unlike a low-entropy password.
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from app.core.config import get_settings

_ph = PasswordHasher()


# ----------------------------- passwords ------------------------------ #
def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _ph.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    return _ph.check_needs_rehash(password_hash)


# --------------------------- access tokens ---------------------------- #
class TokenError(Exception):
    """Raised when an access token is missing, invalid, or expired."""


def create_access_token(
    *,
    subject: str,
    org_id: str,
    roles: list[str],
    permissions: list[str],
) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": subject,
        "org_id": org_id,
        "roles": roles,
        "permissions": permissions,
        "type": "access",
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_ttl_minutes),
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    try:
        payload: dict[str, Any] = jwt.decode(
            token, settings.jwt_secret, algorithms=[settings.jwt_algorithm]
        )
    except jwt.PyJWTError as exc:  # expired, bad signature, malformed
        raise TokenError(str(exc)) from exc
    if payload.get("type") != "access":
        raise TokenError("wrong token type")
    return payload


# --------------------------- refresh tokens --------------------------- #
@dataclass(frozen=True)
class RefreshTokenValue:
    raw: str  # goes into the httpOnly cookie
    token_hash: str  # persisted


def generate_refresh_token() -> RefreshTokenValue:
    raw = secrets.token_urlsafe(48)
    return RefreshTokenValue(raw=raw, token_hash=hash_refresh_token(raw))


def hash_refresh_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def refresh_expiry() -> datetime:
    return datetime.now(UTC) + timedelta(days=get_settings().refresh_token_ttl_days)
