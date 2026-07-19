"""API v1 aggregate router.

Resource routers (auth, resumes, candidates, jobs, search, …) are registered
here as they are implemented.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.routers import auth, candidates, resumes

api_router = APIRouter()
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(resumes.router, prefix="/resumes", tags=["resumes"])
api_router.include_router(candidates.router, prefix="/candidates", tags=["candidates"])
