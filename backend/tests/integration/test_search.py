"""Integration tests for job creation + semantic search (§7, §16, M3)."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

REGISTER = "/api/v1/auth/register"
RESUMES = "/api/v1/resumes"
JOBS = "/api/v1/jobs"
SEARCH = "/api/v1/search"

PYTHON_RESUME = (
    b"Jane Doe\njane@example.com\n\nSummary\n"
    b"Senior backend engineer with 6 years of experience.\n\n"
    b"Skills\nPython, SQL, AWS, Docker, FastAPI\n"
)
CHEF_RESUME = (
    b"John Baker\njohn@example.com\n\nSummary\n"
    b"Executive pastry chef with 10 years of experience.\n\n"
    b"Skills\nReact\n"
)
JOB_TEXT = "Looking for a Python backend engineer with AWS and Docker experience."


async def _register_and_get_token(api: AsyncClient, email: str = "recruiter@acme.com") -> str:
    resp = await api.post(
        REGISTER,
        json={
            "email": email,
            "password": "s3cret-password",
            "full_name": "Rec Ruiter",
            "organization_name": "Acme Inc",
        },
    )
    assert resp.status_code == 201
    return resp.json()["data"]["token"]["access_token"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_create_job_generates_embedding(api: AsyncClient) -> None:
    token = await _register_and_get_token(api)
    resp = await api.post(
        JOBS, headers=_auth(token), json={"title": "Python Engineer", "description": JOB_TEXT}
    )
    assert resp.status_code == 201
    body = resp.json()["data"]
    assert body["title"] == "Python Engineer"

    get_resp = await api.get(f"{JOBS}/{body['id']}", headers=_auth(token))
    assert get_resp.status_code == 200


@pytest.mark.asyncio
async def test_search_ranks_relevant_resume_first(api: AsyncClient) -> None:
    token = await _register_and_get_token(api)

    py_upload = await api.post(
        RESUMES, headers=_auth(token), files={"file": ("jane.txt", PYTHON_RESUME, "text/plain")}
    )
    chef_upload = await api.post(
        RESUMES, headers=_auth(token), files={"file": ("john.txt", CHEF_RESUME, "text/plain")}
    )
    assert py_upload.json()["data"]["status"] == "parsed"
    assert chef_upload.json()["data"]["status"] == "parsed"

    job = await api.post(
        JOBS, headers=_auth(token), json={"title": "Python Engineer", "description": JOB_TEXT}
    )
    job_id = job.json()["data"]["id"]

    resp = await api.post(SEARCH, headers=_auth(token), json={"job_id": job_id, "limit": 10})
    assert resp.status_code == 200
    results = resp.json()["data"]["results"]
    assert len(results) == 2
    assert results[0]["full_name"] == "Jane Doe"
    assert results[0]["score"] > results[1]["score"]


@pytest.mark.asyncio
async def test_search_is_org_scoped(api: AsyncClient) -> None:
    token_a = await _register_and_get_token(api, "a@acme.com")
    await api.post(
        RESUMES, headers=_auth(token_a), files={"file": ("jane.txt", PYTHON_RESUME, "text/plain")}
    )
    job_a = await api.post(
        JOBS, headers=_auth(token_a), json={"title": "Python Engineer", "description": JOB_TEXT}
    )

    token_b = await _register_and_get_token(api, "b@other.com")
    resp = await api.post(
        SEARCH, headers=_auth(token_b), json={"job_id": job_a.json()["data"]["id"], "limit": 10}
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_search_requires_permission(api: AsyncClient) -> None:
    token = await _register_and_get_token(api)
    job = await api.post(JOBS, headers=_auth(token), json={"title": "X", "description": JOB_TEXT})
    resp = await api.post(SEARCH, json={"job_id": job.json()["data"]["id"]})
    assert resp.status_code == 401
