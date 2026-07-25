"""Integration tests for AI resume matching (§11, §16, M4)."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

REGISTER = "/api/v1/auth/register"
RESUMES = "/api/v1/resumes"
JOBS = "/api/v1/jobs"
MATCH = "/api/v1/match"
MATCH_BY_JOB = "/api/v1/match/by-job"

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
        JOBS, headers=_auth(token), json={"title": "Python Engineer", "description": JOB_TEXT}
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

    # Milestone 3 fields.
    assert data["full_name"] == "Jane Doe"
    assert 0.0 <= data["education_score"] <= 1.0
    assert data["hiring_recommendation"] in {
        "Strongly Recommend",
        "Recommend",
        "Consider with Reservations",
        "Not Recommended",
    }
    assert 0.0 <= data["confidence_score"] <= 1.0
    assert len(data["strengths"]) > 0
    assert data["weaknesses"] == ["Missing skills: Kubernetes"]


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


@pytest.mark.asyncio
async def test_match_by_job_ranks_candidates(api: AsyncClient) -> None:
    """Milestone 3 workflow: retrieve job -> pgvector search -> top-N
    candidates -> full match analysis on each, ranked by overall score."""
    token = await _register_and_get_token(api)
    await api.post(
        RESUMES, headers=_auth(token), files={"file": ("jane.txt", PYTHON_RESUME, "text/plain")}
    )
    await api.post(
        RESUMES, headers=_auth(token), files={"file": ("john.txt", CHEF_RESUME, "text/plain")}
    )
    job = await api.post(
        JOBS, headers=_auth(token), json={"title": "Python Engineer", "description": JOB_TEXT}
    )
    job_id = job.json()["data"]["id"]

    resp = await api.post(MATCH_BY_JOB, headers=_auth(token), json={"job_id": job_id, "limit": 10})
    assert resp.status_code == 200
    body = resp.json()["data"]
    assert body["job_id"] == job_id
    results = body["results"]
    assert len(results) == 2
    assert results[0]["full_name"] == "Jane Doe"
    assert results[0]["overall_score"] > results[1]["overall_score"]
    assert results[0]["hiring_recommendation"]
    assert results[1]["missing_skills"]  # the chef resume has no matching skills

    # Milestone 4: ranked by the trained model's predicted probability.
    assert results[0]["ml_probability"] >= results[1]["ml_probability"]
    for result in results:
        assert 0.0 <= result["ml_probability"] <= 1.0
        assert result["ml_suitability_score"] == round(result["ml_probability"] * 100, 2)
        assert result["ml_model_version"] in {
            "logistic_regression",
            "random_forest",
            "xgboost",
        }


@pytest.mark.asyncio
async def test_match_model_info(api: AsyncClient) -> None:
    token = await _register_and_get_token(api)
    resp = await api.get("/api/v1/match/model-info", headers=_auth(token))
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["algorithm"] in {"logistic_regression", "random_forest", "xgboost"}
    assert set(data["candidate_metrics"]) == {"logistic_regression", "random_forest", "xgboost"}
    assert set(data["feature_importance"]) == {
        "embedding_similarity",
        "skill_overlap",
        "experience_score",
        "education_score",
        "certifications_count",
        "resume_length",
        "keyword_overlap",
    }
    assert data["dataset_size"] > 0


@pytest.mark.asyncio
async def test_match_model_info_requires_authentication(api: AsyncClient) -> None:
    resp = await api.get("/api/v1/match/model-info")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_match_by_job_respects_limit(api: AsyncClient) -> None:
    token = await _register_and_get_token(api)
    await api.post(
        RESUMES, headers=_auth(token), files={"file": ("jane.txt", PYTHON_RESUME, "text/plain")}
    )
    await api.post(
        RESUMES, headers=_auth(token), files={"file": ("john.txt", CHEF_RESUME, "text/plain")}
    )
    job = await api.post(
        JOBS, headers=_auth(token), json={"title": "Python Engineer", "description": JOB_TEXT}
    )
    job_id = job.json()["data"]["id"]

    resp = await api.post(MATCH_BY_JOB, headers=_auth(token), json={"job_id": job_id, "limit": 1})
    assert resp.status_code == 200
    assert len(resp.json()["data"]["results"]) == 1


@pytest.mark.asyncio
async def test_match_by_job_not_found(api: AsyncClient) -> None:
    token = await _register_and_get_token(api)
    resp = await api.post(
        MATCH_BY_JOB,
        headers=_auth(token),
        json={"job_id": "00000000-0000-0000-0000-000000000000"},
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_match_by_job_is_org_scoped(api: AsyncClient) -> None:
    token_a = await _register_and_get_token(api)
    job = await api.post(
        JOBS, headers=_auth(token_a), json={"title": "Python Engineer", "description": JOB_TEXT}
    )
    job_id = job.json()["data"]["id"]

    resp_a = await api.post(
        REGISTER,
        json={
            "email": "b@other.com",
            "password": "s3cret-password",
            "full_name": "Other Recruiter",
            "organization_name": "Other Inc",
        },
    )
    token_b = resp_a.json()["data"]["token"]["access_token"]

    resp = await api.post(MATCH_BY_JOB, headers=_auth(token_b), json={"job_id": job_id})
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_match_by_job_requires_permission(api: AsyncClient) -> None:
    token = await _register_and_get_token(api)
    job_id, _ = await _setup_job_and_candidate(api, token)

    resp = await api.post(MATCH_BY_JOB, json={"job_id": job_id})
    assert resp.status_code == 401
