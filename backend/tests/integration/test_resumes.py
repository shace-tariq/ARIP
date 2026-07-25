"""Integration tests for resume upload, status, and candidate creation (§9, §16).

Uses the `api` fixture's FakeStorage/FakeEmbedder so the full extraction ->
structured-extraction -> embedding -> persistence pipeline runs for real,
synchronously, within the request — no Supabase required.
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

    assert resp.status_code == 200
    body = resp.json()["data"]
    assert body["status"] == "parsed"
    assert body["candidate_id"] is not None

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
    assert resp.json()["data"]["file_size_bytes"] > 0
    assert resp.json()["data"]["text_char_count"] > 0


@pytest.mark.asyncio
async def test_list_and_preview_resumes(api: AsyncClient) -> None:
    token = await _register_and_get_token(api)
    upload = await api.post(
        RESUMES,
        headers=_auth_headers(token),
        files={"file": ("resume.txt", _RESUME_TEXT.encode(), "text/plain")},
    )
    resume_id = upload.json()["data"]["id"]

    listed = await api.get(RESUMES, headers=_auth_headers(token))
    assert listed.status_code == 200
    items = listed.json()["data"]["items"]
    assert [item["id"] for item in items] == [resume_id]
    assert items[0]["original_filename"] == "resume.txt"

    preview = await api.get(f"{RESUMES}/{resume_id}/preview", headers=_auth_headers(token))
    assert preview.status_code == 200
    body = preview.json()["data"]
    assert body["id"] == resume_id
    assert "Jane Doe" in body["raw_text"]
    assert body["text_char_count"] == len(body["raw_text"])


@pytest.mark.asyncio
async def test_replace_resume_reprocesses_candidate(api: AsyncClient) -> None:
    token = await _register_and_get_token(api)
    upload = await api.post(
        RESUMES,
        headers=_auth_headers(token),
        files={"file": ("resume.txt", _RESUME_TEXT.encode(), "text/plain")},
    )
    resume_id = upload.json()["data"]["id"]
    original_candidate_id = upload.json()["data"]["candidate_id"]

    replacement_text = (
        "John Smith\n"
        "john.smith@example.com\n"
        "(555) 987-6543\n\n"
        "Engineering lead with 8 years of experience.\n\n"
        "Skills\n"
        "React, Kubernetes, FastAPI\n"
    )
    replaced = await api.put(
        f"{RESUMES}/{resume_id}",
        headers=_auth_headers(token),
        files={"file": ("replacement.txt", replacement_text.encode(), "text/plain")},
    )

    assert replaced.status_code == 200
    body = replaced.json()["data"]
    assert body["id"] == resume_id
    assert body["candidate_id"] is not None
    assert body["candidate_id"] != original_candidate_id
    assert body["original_filename"] == "replacement.txt"

    candidate_resp = await api.get(
        f"/api/v1/candidates/{body['candidate_id']}", headers=_auth_headers(token)
    )
    candidate = candidate_resp.json()["data"]
    assert candidate["full_name"] == "John Smith"
    assert candidate["email"] == "john.smith@example.com"
    skill_names = {s["canonical_name"] for s in candidate["skills"]}
    assert skill_names == {"React", "Kubernetes", "FastAPI"}


@pytest.mark.asyncio
async def test_delete_resume_removes_resume_and_candidate(api: AsyncClient) -> None:
    token = await _register_and_get_token(api)
    upload = await api.post(
        RESUMES,
        headers=_auth_headers(token),
        files={"file": ("resume.txt", _RESUME_TEXT.encode(), "text/plain")},
    )
    resume_id = upload.json()["data"]["id"]
    candidate_id = upload.json()["data"]["candidate_id"]

    deleted = await api.delete(f"{RESUMES}/{resume_id}", headers=_auth_headers(token))
    assert deleted.status_code == 200
    assert deleted.json()["data"]["detail"] == "Resume deleted."

    status_resp = await api.get(f"{RESUMES}/{resume_id}", headers=_auth_headers(token))
    assert status_resp.status_code == 404

    candidate_resp = await api.get(
        f"/api/v1/candidates/{candidate_id}", headers=_auth_headers(token)
    )
    assert candidate_resp.status_code == 404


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
    assert first.json()["data"]["status"] == second.json()["data"]["status"] == "parsed"
