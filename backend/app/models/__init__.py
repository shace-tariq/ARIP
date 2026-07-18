"""SQLAlchemy ORM models (§6).

Importing every model here ensures they are registered on ``Base.metadata``
so Alembic autogenerate and ``create_all`` (tests) see the full schema.
"""

from app.models.audit_log import AuditLog
from app.models.organization import Organization
from app.models.profile import Preferences, Profile
from app.models.rbac import Permission, Role, role_permissions, user_roles
from app.models.refresh_token import RefreshToken
from app.models.user import User

__all__ = [
    "AuditLog",
    "Organization",
    "Permission",
    "Preferences",
    "Profile",
    "RefreshToken",
    "Role",
    "User",
    "role_permissions",
    "user_roles",
]
