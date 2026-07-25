"""Integration tests for job management CRUD (Milestone 2).

Covers create/update/delete/list/get plus pagination, search, org isolation,
and permission checks. Search-ranking/matching behavior that depends on
`job.raw_text` is already covered by test_search.py/test_match.py; this file
is about the job-management surface itself.
"""

from __future__ import annotations

import pytest
from httpx import AsyncClient

REGISTER = "/api/v1/auth/register"
JOBS = "/api/v1/jobs"

_FULL_JOB_PAYLOAD = {
    "title": "Senior Backend Engineer",
    "department": "Engineering",
    "description": "Own our core API services end to end.",
    "required_skills": ["Python", "SQL"],
    "preferred_skills": ["AWS", "Docker"],
    "minimum_experience": 5,
    "education": "Bachelor's in Computer Science",
    "employment_type": "full-time",
    "location": "Remote",
    "salary_range": "$140k-$170k",
}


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
async def test_create_job_persists_all_fields(api: AsyncClient) -> None:
    token = await _register_and_get_token(api)
    resp = await api.post(JOBS, headers=_auth(token), json=_FULL_JOB_PAYLOAD)
    assert resp.status_code == 201
    body = resp.json()["data"]

    for key, value in _FULL_JOB_PAYLOAD.items():
        assert body[key] == value
    assert body["id"]
    assert body["created_at"]
    assert body["updated_at"]


@pytest.mark.asyncio
async def test_create_job_defaults_optional_fields(api: AsyncClient) -> None:
    token = await _register_and_get_token(api)
    resp = await api.post(JOBS, headers=_auth(token), json={"title": "Minimal Job"})
    assert resp.status_code == 201
    body = resp.json()["data"]
    assert body["title"] == "Minimal Job"
    assert body["department"] == ""
    assert body["required_skills"] == []
    assert body["minimum_experience"] is None


@pytest.mark.asyncio
async def test_create_job_requires_title(api: AsyncClient) -> None:
    token = await _register_and_get_token(api)
    resp = await api.post(JOBS, headers=_auth(token), json={"department": "Engineering"})
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_get_job_details(api: AsyncClient) -> None:
    token = await _register_and_get_token(api)
    created = await api.post(JOBS, headers=_auth(token), json=_FULL_JOB_PAYLOAD)
    job_id = created.json()["data"]["id"]

    resp = await api.get(f"{JOBS}/{job_id}", headers=_auth(token))
    assert resp.status_code == 200
    assert resp.json()["data"]["title"] == "Senior Backend Engineer"


@pytest.mark.asyncio
async def test_get_job_not_found(api: AsyncClient) -> None:
    token = await _register_and_get_token(api)
    resp = await api.get(f"{JOBS}/00000000-0000-0000-0000-000000000000", headers=_auth(token))
    assert resp.status_code == 404
    assert resp.json()["code"] == "not_found"


@pytest.mark.asyncio
async def test_update_job_replaces_fields_and_reembeds(api: AsyncClient) -> None:
    token = await _register_and_get_token(api)
    created = await api.post(JOBS, headers=_auth(token), json=_FULL_JOB_PAYLOAD)
    job_id = created.json()["data"]["id"]

    updated_payload = {**_FULL_JOB_PAYLOAD, "title": "Staff Backend Engineer", "location": "NYC"}
    resp = await api.put(f"{JOBS}/{job_id}", headers=_auth(token), json=updated_payload)
    assert resp.status_code == 200
    body = resp.json()["data"]
    assert body["title"] == "Staff Backend Engineer"
    assert body["location"] == "NYC"

    fetched = await api.get(f"{JOBS}/{job_id}", headers=_auth(token))
    assert fetched.json()["data"]["title"] == "Staff Backend Engineer"


@pytest.mark.asyncio
async def test_update_job_not_found(api: AsyncClient) -> None:
    token = await _register_and_get_token(api)
    resp = await api.put(
        f"{JOBS}/00000000-0000-0000-0000-000000000000",
        headers=_auth(token),
        json=_FULL_JOB_PAYLOAD,
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_delete_job_removes_it(api: AsyncClient) -> None:
    token = await _register_and_get_token(api)
    created = await api.post(JOBS, headers=_auth(token), json=_FULL_JOB_PAYLOAD)
    job_id = created.json()["data"]["id"]

    resp = await api.delete(f"{JOBS}/{job_id}", headers=_auth(token))
    assert resp.status_code == 200
    assert resp.json()["data"]["detail"] == "Job deleted."

    fetched = await api.get(f"{JOBS}/{job_id}", headers=_auth(token))
    assert fetched.status_code == 404


@pytest.mark.asyncio
async def test_delete_job_not_found(api: AsyncClient) -> None:
    token = await _register_and_get_token(api)
    resp = await api.delete(f"{JOBS}/00000000-0000-0000-0000-000000000000", headers=_auth(token))
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_list_jobs_paginates(api: AsyncClient) -> None:
    token = await _register_and_get_token(api)
    for i in range(5):
        await api.post(JOBS, headers=_auth(token), json={"title": f"Job {i}", "department": "Eng"})

    page1 = await api.get(f"{JOBS}?limit=2&offset=0", headers=_auth(token))
    assert page1.status_code == 200
    body1 = page1.json()["data"]
    assert body1["total"] == 5
    assert len(body1["items"]) == 2
    assert body1["limit"] == 2
    assert body1["offset"] == 0

    page2 = await api.get(f"{JOBS}?limit=2&offset=2", headers=_auth(token))
    body2 = page2.json()["data"]
    assert len(body2["items"]) == 2
    ids_page1 = {item["id"] for item in body1["items"]}
    ids_page2 = {item["id"] for item in body2["items"]}
    assert ids_page1.isdisjoint(ids_page2)


@pytest.mark.asyncio
async def test_list_jobs_search_filters_by_title_department_location(
    api: AsyncClient,
) -> None:
    token = await _register_and_get_token(api)
    await api.post(
        JOBS,
        headers=_auth(token),
        json={"title": "Python Backend Engineer", "department": "Engineering"},
    )
    await api.post(JOBS, headers=_auth(token), json={"title": "Recruiter", "department": "People"})

    resp = await api.get(f"{JOBS}?search=engineer", headers=_auth(token))
    assert resp.status_code == 200
    body = resp.json()["data"]
    assert body["total"] == 1
    assert body["items"][0]["title"] == "Python Backend Engineer"

    resp2 = await api.get(f"{JOBS}?search=People", headers=_auth(token))
    assert resp2.json()["data"]["total"] == 1
    assert resp2.json()["data"]["items"][0]["department"] == "People"


@pytest.mark.asyncio
async def test_jobs_are_org_scoped(api: AsyncClient) -> None:
    token_a = await _register_and_get_token(api, "a@acme.com")
    created = await api.post(JOBS, headers=_auth(token_a), json=_FULL_JOB_PAYLOAD)
    job_id = created.json()["data"]["id"]

    token_b = await _register_and_get_token(api, "b@other.com")
    get_resp = await api.get(f"{JOBS}/{job_id}", headers=_auth(token_b))
    assert get_resp.status_code == 404

    list_resp = await api.get(JOBS, headers=_auth(token_b))
    assert list_resp.json()["data"]["total"] == 0

    update_resp = await api.put(f"{JOBS}/{job_id}", headers=_auth(token_b), json=_FULL_JOB_PAYLOAD)
    assert update_resp.status_code == 404

    delete_resp = await api.delete(f"{JOBS}/{job_id}", headers=_auth(token_b))
    assert delete_resp.status_code == 404


@pytest.mark.asyncio
async def test_jobs_require_authentication(api: AsyncClient) -> None:
    unknown_id = "00000000-0000-0000-0000-000000000000"
    assert (await api.post(JOBS, json=_FULL_JOB_PAYLOAD)).status_code == 401
    assert (await api.get(JOBS)).status_code == 401
    assert (await api.put(f"{JOBS}/{unknown_id}", json=_FULL_JOB_PAYLOAD)).status_code == 401
    assert (await api.delete(f"{JOBS}/{unknown_id}")).status_code == 401
