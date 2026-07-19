"""API v1 aggregate router.

Resource routers (auth, resumes, candidates, jobs, search, match, …) are
registered here as they are implemented.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.routers import auth, candidates, jobs, match, resumes, search

api_router = APIRouter()
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(resumes.router, prefix="/resumes", tags=["resumes"])
api_router.include_router(candidates.router, prefix="/candidates", tags=["candidates"])
api_router.include_router(jobs.router, prefix="/jobs", tags=["jobs"])
api_router.include_router(search.router, prefix="/search", tags=["search"])
api_router.include_router(match.router, prefix="/match", tags=["match"])
