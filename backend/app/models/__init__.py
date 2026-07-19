"""SQLAlchemy ORM models (§6).

Importing every model here ensures they are registered on ``Base.metadata``
so Alembic autogenerate and ``create_all`` (tests) see the full schema.
"""

from app.models.audit_log import AuditLog
from app.models.candidate import Candidate
from app.models.candidate_skill import CandidateSkill
from app.models.organization import Organization
from app.models.profile import Preferences, Profile
from app.models.rbac import Permission, Role, role_permissions, user_roles
from app.models.refresh_token import RefreshToken
from app.models.resume import Resume
from app.models.skill import Skill
from app.models.user import User

__all__ = [
    "AuditLog",
    "Candidate",
    "CandidateSkill",
    "Organization",
    "Permission",
    "Preferences",
    "Profile",
    "RefreshToken",
    "Resume",
    "Role",
    "Skill",
    "User",
    "role_permissions",
    "user_roles",
]
