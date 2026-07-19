"""Integration tests for AI resume matching (§11, §16, M4)."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

REGISTER = "/api/v1/auth/register"
RESUMES = "/api/v1/resumes"
JOBS = "/api/v1/jobs"
MATCH = "/api/v1/match"

PYTHON_RESUME = (
    b"Jane Doe\njane@example.com\n\nSummary\n"
    b"Senior backend engineer with 6 years of experience.\n\n"
    b"Skills\nPython, SQL, AWS, Docker, FastAPI\n"
)
JOB_TEXT = (
    "Looking for a Python backend engineer with 5+ years of experience, "
    "AWS and Docker experience to build FastAPI services. Kubernetes a plus."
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


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _setup_job_and_candidate(api: AsyncClient, token: str) -> tuple[str, str]:
    upload = await api.post(
        RESUMES, headers=_auth(token), files={"file": ("jane.txt", PYTHON_RESUME, "text/plain")}
    )
    candidate_id = upload.json()["data"]["candidate_id"]
    job = await api.post(
        JOBS, headers=_auth(token), json={"title": "Python Engineer", "raw_text": JOB_TEXT}
    )
    return job.json()["data"]["id"], candidate_id


@pytest.mark.asyncio
async def test_match_computes_score_and_explanation(api: AsyncClient) -> None:
    token = await _register_and_get_token(api)
    job_id, candidate_id = await _setup_job_and_candidate(api, token)

    resp = await api.post(
        MATCH, headers=_auth(token), json={"job_id": job_id, "candidate_id": candidate_id}
    )
    assert resp.status_code == 200
    data = resp.json()["data"]

    assert 0.0 <= data["overall_score"] <= 1.0
    assert set(data["matched_skills"]) == {"Python", "AWS", "Docker", "FastAPI"}
    assert data["missing_skills"] == ["Kubernetes"]
    assert data["candidate_years"] == 6
    assert data["required_years"] == 5
    assert data["experience_score"] == 1.0
    assert data["explanation_model"] == "mock-1"
    assert "Jane Doe" in data["explanation"] or "Python" in data["explanation"]


@pytest.mark.asyncio
async def test_match_is_idempotent_upsert(api: AsyncClient) -> None:
    token = await _register_and_get_token(api)
    job_id, candidate_id = await _setup_job_and_candidate(api, token)

    first = await api.post(
        MATCH, headers=_auth(token), json={"job_id": job_id, "candidate_id": candidate_id}
    )
    second = await api.post(
        MATCH, headers=_auth(token), json={"job_id": job_id, "candidate_id": candidate_id}
    )
    assert first.status_code == second.status_code == 200
    assert first.json()["data"]["overall_score"] == second.json()["data"]["overall_score"]


@pytest.mark.asyncio
async def test_match_not_found_for_unknown_job(api: AsyncClient) -> None:
    token = await _register_and_get_token(api)
    _, candidate_id = await _setup_job_and_candidate(api, token)

    resp = await api.post(
        MATCH,
        headers=_auth(token),
        json={
            "job_id": "00000000-0000-0000-0000-000000000000",
            "candidate_id": candidate_id,
        },
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_match_requires_permission(api: AsyncClient) -> None:
    token = await _register_and_get_token(api)
    job_id, candidate_id = await _setup_job_and_candidate(api, token)

    resp = await api.post(MATCH, json={"job_id": job_id, "candidate_id": candidate_id})
    assert resp.status_code == 401
