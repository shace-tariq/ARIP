"""Integration tests for the authentication flows (§14)."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

REGISTER = "/api/v1/auth/register"
LOGIN = "/api/v1/auth/login"
REFRESH = "/api/v1/auth/refresh"
LOGOUT = "/api/v1/auth/logout"
ME = "/api/v1/auth/me"

_COOKIE = "tip_refresh"


async def _register(api: AsyncClient, email: str = "owner@acme.com") -> dict:
    resp = await api.post(
        REGISTER,
        json={
            "email": email,
            "password": "s3cret-password",
            "full_name": "Ada Owner",
            "organization_name": "Acme Inc",
        },
    )
    return resp


@pytest.mark.asyncio
async def test_register_creates_admin_and_sets_cookie(api: AsyncClient) -> None:
    resp = await _register(api)

    assert resp.status_code == 201
    body = resp.json()
    assert body["meta"]["trace_id"]
    data = body["data"]
    assert data["user"]["email"] == "owner@acme.com"
    assert "admin" in data["user"]["roles"]
    assert "org:manage" in data["user"]["permissions"]
    assert data["token"]["access_token"]
    # Refresh delivered only as httpOnly cookie.
    assert _COOKIE in resp.cookies
    set_cookie = resp.headers["set-cookie"].lower()
    assert "httponly" in set_cookie
    assert "path=/api/v1/auth" in set_cookie


@pytest.mark.asyncio
async def test_register_duplicate_email_conflicts(api: AsyncClient) -> None:
    await _register(api)
    resp = await _register(api)
    assert resp.status_code == 409
    assert resp.json()["code"] == "conflict"


@pytest.mark.asyncio
async def test_login_success_and_failure(api: AsyncClient) -> None:
    await _register(api)

    ok = await api.post(LOGIN, json={"email": "owner@acme.com", "password": "s3cret-password"})
    assert ok.status_code == 200
    assert ok.json()["data"]["token"]["access_token"]

    bad = await api.post(LOGIN, json={"email": "owner@acme.com", "password": "wrong"})
    assert bad.status_code == 401
    assert bad.json()["code"] == "unauthorized"


@pytest.mark.asyncio
async def test_me_requires_and_returns_current_user(api: AsyncClient) -> None:
    reg = await _register(api)
    token = reg.json()["data"]["token"]["access_token"]

    anon = await api.get(ME)
    assert anon.status_code == 401

    authed = await api.get(ME, headers={"Authorization": f"Bearer {token}"})
    assert authed.status_code == 200
    assert authed.json()["data"]["email"] == "owner@acme.com"


@pytest.mark.asyncio
async def test_refresh_rotates_and_detects_reuse(api: AsyncClient) -> None:
    reg = await _register(api)
    original_refresh = reg.cookies[_COOKIE]

    # Normal rotation (client sends current cookie automatically).
    rotated = await api.post(REFRESH)
    assert rotated.status_code == 200
    assert rotated.json()["data"]["token"]["access_token"]
    assert api.cookies[_COOKIE] != original_refresh

    # Replaying the ORIGINAL (now revoked) token triggers reuse detection.
    reuse = await api.post(REFRESH, cookies={_COOKIE: original_refresh})
    assert reuse.status_code == 401

    # Family is revoked: the rotated token no longer works either.
    after = await api.post(REFRESH)
    assert after.status_code == 401


@pytest.mark.asyncio
async def test_logout_revokes_refresh(api: AsyncClient) -> None:
    await _register(api)

    out = await api.post(LOGOUT)
    assert out.status_code == 200

    # Refresh after logout must fail (family revoked).
    resp = await api.post(REFRESH)
    assert resp.status_code == 401
