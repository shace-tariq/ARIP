"""Authentication service (§14).

Owns the register / login / refresh / logout use cases and their audit
trail. Transaction policy: each method commits on success; on an
authentication failure it commits the audit record, then raises. HTTP
concerns (cookies, status codes) live in the router, not here.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AuthenticationError, ConflictError
from app.core.logging import get_logger
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    refresh_expiry,
    verify_password,
)
from app.models.profile import Preferences, Profile
from app.models.user import User
from app.repositories.audit_log import AuditLogRepository
from app.repositories.organization import OrganizationRepository
from app.repositories.refresh_token import RefreshTokenRepository
from app.repositories.role import RoleRepository
from app.repositories.user import UserRepository

logger = get_logger(__name__)

DEFAULT_OWNER_ROLE = "admin"


@dataclass(frozen=True)
class ClientContext:
    ip_address: str = ""
    user_agent: str = ""


@dataclass(frozen=True)
class AuthResult:
    user: User
    access_token: str
    expires_in: int
    refresh_raw: str


class AuthService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.users = UserRepository(session)
        self.orgs = OrganizationRepository(session)
        self.roles = RoleRepository(session)
        self.tokens = RefreshTokenRepository(session)
        self.audit = AuditLogRepository(session)

    # ------------------------------------------------------------------ #
    async def register(
        self,
        *,
        email: str,
        password: str,
        full_name: str,
        organization_name: str,
        ctx: ClientContext,
    ) -> AuthResult:
        email = email.lower()
        if await self.users.email_exists(email):
            raise ConflictError("An account with this email already exists.")

        org = await self.orgs.create(organization_name)

        owner_role = await self.roles.get_by_name(DEFAULT_OWNER_ROLE)
        if owner_role is None:  # pragma: no cover - seed guarantees this
            raise RuntimeError("System roles are not seeded; run migrations.")

        user = User(
            org_id=org.id,
            email=email,
            password_hash=hash_password(password),
            is_active=True,
        )
        user.roles.append(owner_role)
        user.profile = Profile(full_name=full_name)
        user.preferences = Preferences()
        self.users.add(user)
        await self.session.flush()

        result = await self._issue_tokens(user, ctx)
        await self.audit.record(
            action="user.registered",
            user_id=user.id,
            org_id=org.id,
            entity_type="user",
            entity_id=str(user.id),
            ip_address=ctx.ip_address,
            user_agent=ctx.user_agent,
        )
        await self.session.commit()
        return result

    # ------------------------------------------------------------------ #
    async def login(self, *, email: str, password: str, ctx: ClientContext) -> AuthResult:
        user = await self.users.get_by_email(email.lower())
        if user is None or not user.is_active or not verify_password(user.password_hash, password):
            await self.audit.record(
                action="user.login_failed",
                user_id=user.id if user else None,
                org_id=user.org_id if user else None,
                ip_address=ctx.ip_address,
                user_agent=ctx.user_agent,
                metadata={"email": email.lower()},
            )
            await self.session.commit()
            raise AuthenticationError("Invalid email or password.")

        result = await self._issue_tokens(user, ctx)
        await self.audit.record(
            action="user.login",
            user_id=user.id,
            org_id=user.org_id,
            ip_address=ctx.ip_address,
            user_agent=ctx.user_agent,
        )
        await self.session.commit()
        return result

    # ------------------------------------------------------------------ #
    async def refresh(self, *, raw_token: str, ctx: ClientContext) -> AuthResult:
        token = await self.tokens.get_by_hash(hash_refresh_token(raw_token))
        if token is None:
            raise AuthenticationError("Invalid refresh token.")

        # Reuse detection: a revoked token being replayed => revoke the family.
        if not token.is_active:
            await self.tokens.revoke_family(token.family_id)
            await self.audit.record(
                action="token.reuse_detected",
                user_id=token.user_id,
                entity_type="refresh_token",
                entity_id=str(token.id),
                ip_address=ctx.ip_address,
                user_agent=ctx.user_agent,
            )
            await self.session.commit()
            raise AuthenticationError("Refresh token has been revoked.")

        expires_at = token.expires_at
        if expires_at.tzinfo is None:  # SQLite may return naive datetimes
            expires_at = expires_at.replace(tzinfo=UTC)
        if expires_at < datetime.now(UTC):
            await self.tokens.revoke(token)
            await self.session.commit()
            raise AuthenticationError("Refresh token has expired.")

        user = await self.users.get_by_id(token.user_id)
        if user is None or not user.is_active:
            raise AuthenticationError("Account is not active.")

        # Rotate within the same family.
        new_refresh = generate_refresh_token()
        new_row = await self.tokens.create(
            user_id=user.id,
            family_id=token.family_id,
            token_hash=new_refresh.token_hash,
            expires_at=refresh_expiry(),
            user_agent=ctx.user_agent,
            ip_address=ctx.ip_address,
        )
        await self.tokens.revoke(token, replaced_by=new_row.id)

        access_token, expires_in = self._access_token_for(user)
        await self.audit.record(
            action="token.refreshed",
            user_id=user.id,
            org_id=user.org_id,
            ip_address=ctx.ip_address,
            user_agent=ctx.user_agent,
        )
        await self.session.commit()
        return AuthResult(
            user=user,
            access_token=access_token,
            expires_in=expires_in,
            refresh_raw=new_refresh.raw,
        )

    # ------------------------------------------------------------------ #
    async def logout(self, *, raw_token: str | None, ctx: ClientContext) -> None:
        if not raw_token:
            return
        token = await self.tokens.get_by_hash(hash_refresh_token(raw_token))
        if token is not None:
            await self.tokens.revoke_family(token.family_id)
            await self.audit.record(
                action="user.logout",
                user_id=token.user_id,
                ip_address=ctx.ip_address,
                user_agent=ctx.user_agent,
            )
            await self.session.commit()

    # ------------------------------------------------------------------ #
    async def _issue_tokens(self, user: User, ctx: ClientContext) -> AuthResult:
        refresh = generate_refresh_token()
        await self.tokens.create(
            user_id=user.id,
            family_id=uuid.uuid4(),
            token_hash=refresh.token_hash,
            expires_at=refresh_expiry(),
            user_agent=ctx.user_agent,
            ip_address=ctx.ip_address,
        )
        access_token, expires_in = self._access_token_for(user)
        return AuthResult(
            user=user,
            access_token=access_token,
            expires_in=expires_in,
            refresh_raw=refresh.raw,
        )

    def _access_token_for(self, user: User) -> tuple[str, int]:
        settings = get_settings()
        token = create_access_token(
            subject=str(user.id),
            org_id=str(user.org_id),
            roles=user.role_names,
            permissions=sorted(user.permission_codes),
        )
        return token, settings.access_token_ttl_minutes * 60
