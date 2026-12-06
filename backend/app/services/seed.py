"""Idempotent database seeding for standard RBAC roles."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import Role

DEFAULT_ROLES: dict[str, str] = {
    "admin": "Full platform administration including user/role management",
    "sre": "Incident response, investigation, and remediation approval",
    "engineer": "Telemetry exploration, documentation upload, and investigation",
    "viewer": "Read-only access to dashboards, incidents, and telemetry",
}


async def ensure_default_roles(db: AsyncSession) -> dict[str, Role]:
    """Ensure standard RBAC roles exist in the database."""
    result = await db.execute(select(Role))
    existing = {role.name: role for role in result.scalars().all()}
    for name, description in DEFAULT_ROLES.items():
        if name not in existing:
            role = Role(name=name, description=description)
            db.add(role)
            existing[name] = role
    await db.flush()
    return existing
