"""Integration tests for resume upload, status, and candidate creation (§9, §16).

Uses the `api` fixture's InlineQueue/FakeStorage so the worker task runs
synchronously within the request — no Redis or MinIO required, but the real
extraction + structured-extraction + persistence pipeline executes.
"""

from __future__ import annotations

import pytest
from httpx import AsyncClient

REGISTER = "/api/v1/auth/register"
RESUMES = "/api/v1/resumes"

_RESUME_TEXT = (
    "Jane Doe\n"
    "jane.doe@example.com\n"
    "(555) 123-4567\n\n"
    "Summary\n"
    "Senior backend engineer with 6 years of experience.\n\n"
    "Skills\n"
    "Python, SQL, AWS, Docker\n"
)


async def _register_and_get_token(api: AsyncClient) -> str:
    resp = await api.post(
        REGISTER,
        json={
            "email": "recruiter@acme.com",
            "password": "s3cret-password",
            "full_name": "Rec Ruiter",
            "organization_name": "Acme Inc",
        },
    )
    assert resp.status_code == 201
    return resp.json()["data"]["token"]["access_token"]


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_upload_resume_parses_and_creates_candidate(api: AsyncClient) -> None:
    token = await _register_and_get_token(api)

    resp = await api.post(
        RESUMES,
        headers=_auth_headers(token),
        files={"file": ("resume.txt", _RESUME_TEXT.encode(), "text/plain")},
    )

    assert resp.status_code == 202
    body = resp.json()["data"]
    assert body["status"] == "parsed"
    assert body["candidate_id"] is not None
    assert api.queue.enqueued[0][0] == "parse_resume"  # type: ignore[attr-defined]

    candidate_resp = await api.get(
        f"/api/v1/candidates/{body['candidate_id']}", headers=_auth_headers(token)
    )
    assert candidate_resp.status_code == 200
    candidate = candidate_resp.json()["data"]
    assert candidate["full_name"] == "Jane Doe"
    assert candidate["email"] == "jane.doe@example.com"
    assert candidate["years_experience"] == 6
    skill_names = {s["canonical_name"] for s in candidate["skills"]}
    assert skill_names == {"Python", "SQL", "AWS", "Docker"}
    assert candidate["parse_confidence"] > 0.5


@pytest.mark.asyncio
async def test_get_resume_status(api: AsyncClient) -> None:
    token = await _register_and_get_token(api)
    upload = await api.post(
        RESUMES,
        headers=_auth_headers(token),
        files={"file": ("resume.txt", b"Just some text.", "text/plain")},
    )
    resume_id = upload.json()["data"]["id"]

    resp = await api.get(f"{RESUMES}/{resume_id}", headers=_auth_headers(token))
    assert resp.status_code == 200
    assert resp.json()["data"]["status"] == "parsed"


@pytest.mark.asyncio
async def test_get_resume_status_not_found(api: AsyncClient) -> None:
    token = await _register_and_get_token(api)
    resp = await api.get(
        f"{RESUMES}/00000000-0000-0000-0000-000000000000", headers=_auth_headers(token)
    )
    assert resp.status_code == 404
    assert resp.json()["code"] == "not_found"


@pytest.mark.asyncio
async def test_upload_requires_authentication(api: AsyncClient) -> None:
    resp = await api.post(RESUMES, files={"file": ("resume.txt", b"hello", "text/plain")})
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_upload_rejects_unsupported_file_type(api: AsyncClient) -> None:
    token = await _register_and_get_token(api)
    resp = await api.post(
        RESUMES,
        headers=_auth_headers(token),
        files={"file": ("resume.exe", b"MZ\x00\x00", "application/octet-stream")},
    )
    assert resp.status_code == 415
    assert resp.json()["code"] == "unsupported_media_type"


@pytest.mark.asyncio
async def test_upload_rejects_oversized_file(api: AsyncClient) -> None:
    token = await _register_and_get_token(api)
    oversized = b"x" * (11 * 1024 * 1024)  # default limit is 10 MB
    resp = await api.post(
        RESUMES,
        headers=_auth_headers(token),
        files={"file": ("resume.txt", oversized, "text/plain")},
    )
    assert resp.status_code == 413
    assert resp.json()["code"] == "payload_too_large"


@pytest.mark.asyncio
async def test_reuploading_identical_file_is_idempotent(api: AsyncClient) -> None:
    token = await _register_and_get_token(api)
    first = await api.post(
        RESUMES,
        headers=_auth_headers(token),
        files={"file": ("resume.txt", b"same content", "text/plain")},
    )
    second = await api.post(
        RESUMES,
        headers=_auth_headers(token),
        files={"file": ("resume.txt", b"same content", "text/plain")},
    )

    assert first.json()["data"]["id"] == second.json()["data"]["id"]
    # Only the first upload enqueues a parse job.
    parse_jobs = [j for j in api.queue.enqueued if j[0] == "parse_resume"]  # type: ignore[attr-defined]
    assert len(parse_jobs) == 1
