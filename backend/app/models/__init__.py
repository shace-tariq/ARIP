"""SQLAlchemy ORM models (§6).

Importing every model here ensures they are registered on ``Base.metadata``
so Alembic autogenerate and ``create_all`` (tests) see the full schema.
"""

from app.models.audit_log import AuditLog
from app.models.candidate import Candidate
from app.models.candidate_skill import CandidateSkill
from app.models.job import Job
from app.models.job_embedding import JobEmbedding
from app.models.match_result import MatchResult
from app.models.organization import Organization
from app.models.profile import Preferences, Profile
from app.models.rbac import Permission, Role, role_permissions, user_roles
from app.models.refresh_token import RefreshToken
from app.models.resume import Resume
from app.models.resume_embedding import ResumeEmbedding
from app.models.skill import Skill
from app.models.user import User

__all__ = [
    "AuditLog",
    "Candidate",
    "CandidateSkill",
    "Job",
    "JobEmbedding",
    "MatchResult",
    "Organization",
    "Permission",
    "Preferences",
    "Profile",
    "RefreshToken",
    "Resume",
    "ResumeEmbedding",
    "Role",
    "Skill",
    "User",
    "role_permissions",
    "user_roles",
]
