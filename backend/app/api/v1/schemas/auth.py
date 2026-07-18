"""Auth request/response DTOs (§14, §15)."""

from __future__ import annotations

import uuid

from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=1, max_length=255)
    organization_name: str = Field(min_length=1, max_length=255)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int  # seconds until the access token expires


class UserResponse(BaseModel):
    id: uuid.UUID
    email: EmailStr
    org_id: uuid.UUID
    full_name: str
    roles: list[str]
    permissions: list[str]


class AuthResponse(BaseModel):
    """Returned by register/login/refresh: the user plus a fresh access token."""

    user: UserResponse
    token: TokenResponse
