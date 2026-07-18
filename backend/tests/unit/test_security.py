"""Unit tests for security primitives (§13, §14)."""

from __future__ import annotations

import pytest

from app.core.security import (
    TokenError,
    create_access_token,
    decode_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)


def test_password_hash_roundtrip() -> None:
    h = hash_password("correct horse battery staple")
    assert h != "correct horse battery staple"
    assert verify_password(h, "correct horse battery staple")
    assert not verify_password(h, "wrong")


def test_verify_password_handles_garbage_hash() -> None:
    assert verify_password("not-a-valid-hash", "whatever") is False


def test_access_token_roundtrip_carries_claims() -> None:
    token = create_access_token(
        subject="user-1",
        org_id="org-1",
        roles=["admin"],
        permissions=["org:manage"],
    )
    payload = decode_access_token(token)
    assert payload["sub"] == "user-1"
    assert payload["org_id"] == "org-1"
    assert payload["roles"] == ["admin"]
    assert payload["permissions"] == ["org:manage"]
    assert payload["type"] == "access"


def test_tampered_token_rejected() -> None:
    token = create_access_token(subject="u", org_id="o", roles=[], permissions=[])
    with pytest.raises(TokenError):
        decode_access_token(token + "tamper")


def test_refresh_token_hash_is_deterministic_and_opaque() -> None:
    value = generate_refresh_token()
    assert value.raw != value.token_hash
    assert value.token_hash == hash_refresh_token(value.raw)
    assert len(value.raw) >= 40
