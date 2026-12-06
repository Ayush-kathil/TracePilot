"""Monitored Service catalog ORM model."""

import uuid

from sqlalchemy import ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class Service(Base, TimestampMixin):
    """Registered microservice or application monitored by TracePilot."""

    __tablename__ = "services"
    __table_args__ = (
        UniqueConstraint("project_id", "name", name="uq_services_project_name"),
        Index("ix_services_org_proj", "organization_id", "project_id"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    organization_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True, index=True
    )
    project_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    environment: Mapped[str] = mapped_column(String(50), default="production", nullable=False)
    owner_team: Mapped[str] = mapped_column(String(100), default="platform", nullable=False)
    tier: Mapped[str] = mapped_column(String(32), default="tier-1", nullable=False)
    health_status: Mapped[str] = mapped_column(
        String(32), default="healthy", nullable=False, index=True
    )
    description: Mapped[str] = mapped_column(String(500), default="", nullable=False)
