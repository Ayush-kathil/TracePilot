"""SQLAlchemy ORM models for remediation proposals, approvals, executions, and verification."""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class RemediationPolicy(Base, TimestampMixin):
    """Configurable authorization and safety policy for an allowlisted action."""

    __tablename__ = "remediation_policies"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    action_name: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    require_approval: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    prevent_self_approval: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    allowed_roles: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    max_executions_per_hour: Mapped[int] = mapped_column(Integer, default=5, nullable=False)


class RemediationProposal(Base, TimestampMixin):
    """Structured remediation proposal generated from validated investigation evidence."""

    __tablename__ = "remediation_proposals"
    __table_args__ = (
        Index("ix_rem_prop_incident_status", "incident_id", "status"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    incident_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    investigation_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("investigations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    action_name: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    target_service: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    parameters: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    problem_description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    expected_outcome: Mapped[str] = mapped_column(Text, default="", nullable=False)
    evidence_refs: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    risk_category: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    risk_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    risk_rationale: Mapped[str] = mapped_column(Text, default="", nullable=False)
    required_permissions: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    preconditions: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    verification_criteria: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict, nullable=False
    )
    rollback_strategy: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="DRAFT", nullable=False, index=True)
    created_by_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    approvals: Mapped[list["RemediationApproval"]] = relationship(
        back_populates="proposal", cascade="all, delete-orphan"
    )
    executions: Mapped[list["RemediationExecution"]] = relationship(
        back_populates="proposal", cascade="all, delete-orphan"
    )
    events: Mapped[list["RemediationExecutionEvent"]] = relationship(
        back_populates="proposal", cascade="all, delete-orphan"
    )
    verifications: Mapped[list["RecoveryVerification"]] = relationship(
        back_populates="proposal", cascade="all, delete-orphan"
    )


class RemediationApproval(Base):
    """Human approval or rejection record for a remediation proposal."""

    __tablename__ = "remediation_approvals"
    __table_args__ = (
        UniqueConstraint("proposal_id", "approver_id", name="uq_proposal_approver"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    proposal_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("remediation_proposals.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    approver_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    approver_email: Mapped[str] = mapped_column(String(255), nullable=False)
    decision: Mapped[str] = mapped_column(String(16), nullable=False)
    reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    decided_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
        nullable=False,
    )

    proposal: Mapped["RemediationProposal"] = relationship(back_populates="approvals")


class RemediationExecution(Base):
    """Idempotent execution record for an approved remediation proposal."""

    __tablename__ = "remediation_executions"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    proposal_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("remediation_proposals.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    idempotency_key: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    action_name: Mapped[str] = mapped_column(String(80), nullable=False)
    target_service: Mapped[str] = mapped_column(String(120), nullable=False)
    parameters: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    previous_state: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    new_state: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="EXECUTING", nullable=False)
    output_summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    error_message: Mapped[str] = mapped_column(Text, default="", nullable=False)
    executed_by_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    proposal: Mapped["RemediationProposal"] = relationship(back_populates="executions")
    rollbacks: Mapped[list["RemediationRollback"]] = relationship(
        back_populates="execution", cascade="all, delete-orphan"
    )


class RemediationExecutionEvent(Base):
    """Auditable timeline event across proposal, approval, execution, and verification."""

    __tablename__ = "remediation_execution_events"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    proposal_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("remediation_proposals.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    execution_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("remediation_executions.id", ondelete="SET NULL"),
        nullable=True,
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    actor_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    message: Mapped[str] = mapped_column(Text, default="", nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
        nullable=False,
        index=True,
    )

    proposal: Mapped["RemediationProposal"] = relationship(back_populates="events")


class RemediationRollback(Base):
    """Rollback execution record restoring pre-remediation simulator state."""

    __tablename__ = "remediation_rollbacks"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    execution_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("remediation_executions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    proposal_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("remediation_proposals.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    rollback_action: Mapped[str] = mapped_column(String(80), nullable=False)
    previous_state: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    restored_state: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    message: Mapped[str] = mapped_column(Text, default="", nullable=False)
    executed_by_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
        nullable=False,
    )

    execution: Mapped["RemediationExecution"] = relationship(back_populates="rollbacks")


class RecoveryVerification(Base):
    """Post-remediation telemetry verification comparing against pre-action baseline."""

    __tablename__ = "recovery_verifications"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    proposal_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("remediation_proposals.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    execution_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("remediation_executions.id", ondelete="SET NULL"),
        nullable=True,
    )
    service_name: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="PENDING", nullable=False, index=True)
    baseline_metrics: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    post_metrics: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    healthy_observations: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    required_observations: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    evaluation_summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
        nullable=False,
    )

    proposal: Mapped["RemediationProposal"] = relationship(back_populates="verifications")
    observations: Mapped[list["RecoveryObservation"]] = relationship(
        back_populates="verification", cascade="all, delete-orphan"
    )


class RecoveryObservation(Base):
    """Individual post-remediation metric check inside a RecoveryVerification."""

    __tablename__ = "recovery_observations"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    verification_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("recovery_verifications.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    metric_name: Mapped[str] = mapped_column(String(120), nullable=False)
    baseline_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    observed_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    threshold: Mapped[float] = mapped_column(Float, nullable=False)
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )

    verification: Mapped["RecoveryVerification"] = relationship(back_populates="observations")
