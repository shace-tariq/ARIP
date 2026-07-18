"""API v1 aggregate router.

Resource routers (auth, resumes, jobs, search, …) are registered here as
they are implemented in later milestones. M0 has none — the health/ready/
metrics endpoints are mounted at the app root, not under /api/v1.
"""

from __future__ import annotations

from fastapi import APIRouter

api_router = APIRouter()

# Example for future milestones:
#   from app.api.v1.routers import auth
#   api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
