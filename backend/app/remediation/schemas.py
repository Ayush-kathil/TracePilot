"""Pydantic v2 schemas for remediation proposals, approvals, execution, and verification."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

ProposalStatus = Literal[
    "DRAFT",
    "PENDING_APPROVAL",
    "APPROVED",
    "REJECTED",
    "EXPIRED",
    "EXECUTING",
    "SUCCEEDED",
    "FAILED",
    "ROLLED_BACK",
    "VERIFICATION_FAILED",
    "CANCELLED",
]
RiskCategory = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
VerificationStatus = Literal[
    "PENDING", "RECOVERED", "PARTIALLY_RECOVERED", "NOT_RECOVERED", "INCONCLUSIVE"
]


class RemediationCreateRequest(BaseModel):
    """Request to generate or create a remediation proposal for an incident."""

    investigation_id: str | None = None
    action_name: str | None = Field(default=None, max_length=80)
    target_service: str | None = Field(default=None, max_length=120)
    parameters: dict[str, Any] = Field(default_factory=dict)
    auto_submit: bool = True
    expires_in_minutes: int = Field(default=60, ge=5, le=1440)


class ApprovalDecisionRequest(BaseModel):
    """Human approval or rejection payload."""

    reason: str = Field(default="", max_length=1000)


class ExecuteProposalRequest(BaseModel):
    """Optional explicit idempotency key for controlled execution."""

    idempotency_key: str | None = Field(default=None, max_length=120)


class PolicyUpdateRequest(BaseModel):
    """Update a remediation policy."""

    enabled: bool | None = None
    require_approval: bool | None = None
    prevent_self_approval: bool | None = None
    allowed_roles: list[str] | None = None
    max_executions_per_hour: int | None = Field(default=None, ge=1, le=100)


class RemediationPolicyResponse(BaseModel):
    """Configured remediation policy."""

    id: str
    name: str
    action_name: str
    enabled: bool
    require_approval: bool
    prevent_self_approval: bool
    allowed_roles: list[str]
    max_executions_per_hour: int


class RemediationApprovalResponse(BaseModel):
    """Recorded human approval/rejection."""

    id: str
    proposal_id: str
    approver_id: str
    approver_email: str
    decision: str
    reason: str
    decided_at: datetime


class RemediationExecutionResponse(BaseModel):
    """Execution record for an approved remediation."""

    id: str
    proposal_id: str
    idempotency_key: str
    action_name: str
    target_service: str
    parameters: dict[str, Any]
    previous_state: dict[str, Any]
    new_state: dict[str, Any]
    status: str
    output_summary: str
    error_message: str
    executed_by_id: str | None
    started_at: datetime
    completed_at: datetime | None
    duration_ms: float


class RemediationRollbackResponse(BaseModel):
    """Rollback execution record."""

    id: str
    execution_id: str
    proposal_id: str
    rollback_action: str
    previous_state: dict[str, Any]
    restored_state: dict[str, Any]
    status: str
    message: str
    created_at: datetime


class RecoveryObservationResponse(BaseModel):
    """Single metric observation check during recovery verification."""

    id: str
    metric_name: str
    baseline_value: float | None
    observed_value: float | None
    threshold: float
    passed: bool
    observed_at: datetime


class RecoveryVerificationResponse(BaseModel):
    """Complete recovery verification assessment."""

    id: str
    proposal_id: str
    execution_id: str | None
    service_name: str
    status: str
    baseline_metrics: dict[str, Any]
    post_metrics: dict[str, Any]
    healthy_observations: int
    required_observations: int
    evaluation_summary: str
    verified_at: datetime | None
    observations: list[RecoveryObservationResponse] = Field(default_factory=list)


class RemediationEventResponse(BaseModel):
    """Auditable remediation timeline event."""

    id: str
    proposal_id: str
    execution_id: str | None
    event_type: str
    actor_id: str | None
    message: str
    payload: dict[str, Any]
    created_at: datetime


class RemediationProposalSummary(BaseModel):
    """Summary item for remediation lists."""

    id: str
    incident_id: str
    investigation_id: str | None
    action_name: str
    target_service: str
    risk_category: str
    risk_score: float
    status: str
    expires_at: datetime
    created_at: datetime
    updated_at: datetime


class RemediationProposalDetail(RemediationProposalSummary):
    """Full remediation proposal with approvals, executions, events, and verification."""

    parameters: dict[str, Any]
    problem_description: str
    expected_outcome: str
    evidence_refs: list[str]
    risk_rationale: str
    required_permissions: list[str]
    preconditions: list[str]
    verification_criteria: dict[str, Any]
    rollback_strategy: str
    created_by_id: str | None
    approvals: list[RemediationApprovalResponse] = Field(default_factory=list)
    executions: list[RemediationExecutionResponse] = Field(default_factory=list)
    events: list[RemediationEventResponse] = Field(default_factory=list)
    latest_verification: RecoveryVerificationResponse | None = None
