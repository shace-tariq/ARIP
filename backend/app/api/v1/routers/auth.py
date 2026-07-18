"""Authentication endpoints (§14, §16).

Access tokens are returned in the JSON body (the client holds them in
memory). The refresh token is delivered only as an httpOnly, Secure,
SameSite cookie scoped to /api/v1/auth — it is never exposed to JS and is
sent by the browser solely to the refresh/logout endpoints.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_client_context, get_current_user, get_db
from app.api.v1.schemas.auth import (
    AuthResponse,
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)
from app.api.v1.schemas.envelope import Envelope, envelope
from app.core.config import get_settings
from app.core.errors import AuthenticationError
from app.core.rate_limit import limiter
from app.models.user import User
from app.services.auth_service import AuthResult, AuthService, ClientContext

router = APIRouter()

_AUTH_LIMIT = get_settings().rate_limit_auth


# ------------------------------ helpers ------------------------------- #
def _user_response(user: User) -> UserResponse:
    return UserResponse(
        id=user.id,
        email=user.email,
        org_id=user.org_id,
        full_name=user.profile.full_name if user.profile else "",
        roles=user.role_names,
        permissions=sorted(user.permission_codes),
    )


def _auth_response(result: AuthResult) -> AuthResponse:
    return AuthResponse(
        user=_user_response(result.user),
        token=TokenResponse(access_token=result.access_token, expires_in=result.expires_in),
    )


def _set_refresh_cookie(response: Response, raw: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=settings.refresh_cookie_name,
        value=raw,
        max_age=settings.refresh_token_ttl_days * 86400,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,  # type: ignore[arg-type]
        domain=settings.cookie_domain,
        path=settings.refresh_cookie_path,
    )


def _clear_refresh_cookie(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(
        key=settings.refresh_cookie_name,
        domain=settings.cookie_domain,
        path=settings.refresh_cookie_path,
    )


def _refresh_from_request(request: Request) -> str | None:
    return request.cookies.get(get_settings().refresh_cookie_name)


# ------------------------------ routes -------------------------------- #
@router.post(
    "/register",
    response_model=Envelope[AuthResponse],
    status_code=status.HTTP_201_CREATED,
)
@limiter.limit(_AUTH_LIMIT)
async def register(
    request: Request,
    response: Response,
    payload: RegisterRequest,
    session: AsyncSession = Depends(get_db),
    ctx: ClientContext = Depends(get_client_context),
) -> Envelope[AuthResponse]:
    result = await AuthService(session).register(
        email=payload.email,
        password=payload.password,
        full_name=payload.full_name,
        organization_name=payload.organization_name,
        ctx=ctx,
    )
    _set_refresh_cookie(response, result.refresh_raw)
    return envelope(_auth_response(result))


@router.post("/login", response_model=Envelope[AuthResponse])
@limiter.limit(_AUTH_LIMIT)
async def login(
    request: Request,
    response: Response,
    payload: LoginRequest,
    session: AsyncSession = Depends(get_db),
    ctx: ClientContext = Depends(get_client_context),
) -> Envelope[AuthResponse]:
    result = await AuthService(session).login(
        email=payload.email, password=payload.password, ctx=ctx
    )
    _set_refresh_cookie(response, result.refresh_raw)
    return envelope(_auth_response(result))


@router.post("/refresh", response_model=Envelope[AuthResponse])
@limiter.limit(_AUTH_LIMIT)
async def refresh(
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_db),
    ctx: ClientContext = Depends(get_client_context),
) -> Envelope[AuthResponse]:
    raw = _refresh_from_request(request)
    if not raw:
        raise AuthenticationError("Missing refresh token.")
    result = await AuthService(session).refresh(raw_token=raw, ctx=ctx)
    _set_refresh_cookie(response, result.refresh_raw)
    return envelope(_auth_response(result))


@router.post("/logout")
async def logout(
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_db),
    ctx: ClientContext = Depends(get_client_context),
) -> Envelope[dict[str, str]]:
    await AuthService(session).logout(raw_token=_refresh_from_request(request), ctx=ctx)
    _clear_refresh_cookie(response)
    return envelope({"detail": "Logged out."})


@router.get("/me", response_model=Envelope[UserResponse])
async def me(current_user: User = Depends(get_current_user)) -> Envelope[UserResponse]:
    return envelope(_user_response(current_user))
