"""Controlled remediation proposals, approvals, execution, rollback, and verification APIs."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_roles
from app.db.session import get_db
from app.incidents.models import Incident
from app.investigation.models import Investigation
from app.models.audit import AuditLog
from app.models.user import User
from app.remediation.approval import (
    ApprovalError,
    approve_proposal,
    cancel_proposal,
    reject_proposal,
    submit_proposal,
)
from app.remediation.executor import ExecutionError, execute_proposal
from app.remediation.models import (
    RemediationExecution,
    RemediationPolicy,
    RemediationProposal,
)
from app.remediation.planner import generate_remediation_proposal
from app.remediation.policy import PolicyViolationError, ensure_default_remediation_policies
from app.remediation.registry import ActionRegistryError
from app.remediation.rollback import RollbackError, rollback_execution
from app.remediation.schemas import (
    ApprovalDecisionRequest,
    ExecuteProposalRequest,
    PolicyUpdateRequest,
    RecoveryVerificationResponse,
    RemediationApprovalResponse,
    RemediationCreateRequest,
    RemediationExecutionResponse,
    RemediationPolicyResponse,
    RemediationProposalDetail,
    RemediationProposalSummary,
    RemediationRollbackResponse,
)
from app.remediation.service import get_proposal_detail, list_proposals
from app.remediation.verification import verify_recovery
from app.schemas.common import PaginatedResponse

router = APIRouter(tags=["remediation"])


async def _get_proposal_or_404(db: AsyncSession, proposal_id: str) -> RemediationProposal:
    prop = (
        await db.execute(
            select(RemediationProposal).where(RemediationProposal.id == proposal_id)
        )
    ).scalar_one_or_none()
    if prop is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Remediation proposal '{proposal_id}' not found",
        )
    return prop


@router.post(
    "/incidents/{incident_id}/remediations",
    response_model=RemediationProposalDetail,
    status_code=status.HTTP_201_CREATED,
)
async def create_remediation_proposal(
    incident_id: str,
    payload: RemediationCreateRequest | None = None,
    current_user: User = Depends(require_roles("admin", "sre", "engineer")),
    db: AsyncSession = Depends(get_db),
) -> RemediationProposalDetail:
    """Generate a risk-assessed, evidence-grounded remediation proposal for an incident."""
    inc = (
        await db.execute(select(Incident).where(Incident.id == incident_id))
    ).scalar_one_or_none()
    if inc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Incident '{incident_id}' not found",
        )

    req = payload or RemediationCreateRequest()
    inv: Investigation | None = None
    if req.investigation_id:
        inv = (
            await db.execute(
                select(Investigation).where(Investigation.id == req.investigation_id)
            )
        ).scalar_one_or_none()
        if inv is None or inv.incident_id != inc.id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Investigation not found for this incident",
            )
    else:
        inv = (
            await db.execute(
                select(Investigation)
                .where(Investigation.incident_id == inc.id)
                .order_by(Investigation.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()

    try:
        prop = await generate_remediation_proposal(
            db,
            incident=inc,
            investigation=inv,
            requested_action=req.action_name,
            requested_service=req.target_service,
            parameters=req.parameters,
            expires_in_minutes=req.expires_in_minutes,
            actor_id=current_user.id,
            auto_submit=req.auto_submit,
        )
    except ActionRegistryError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    db.add(
        AuditLog(
            actor_id=current_user.id,
            action="remediation.proposal_created",
            resource_type="remediation_proposal",
            resource_id=prop.id,
            details={"action_name": prop.action_name, "risk_category": prop.risk_category},
        )
    )
    detail = await get_proposal_detail(db, prop.id)
    assert detail is not None
    return detail


@router.get("/remediations", response_model=PaginatedResponse[RemediationProposalSummary])
async def list_remediations_endpoint(
    incident_id: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[RemediationProposalSummary]:
    """List remediation proposals with optional incident and status filters."""
    return await list_proposals(
        db,
        incident_id=incident_id,
        status_filter=status_filter,
        limit=limit,
        offset=offset,
    )


@router.get("/remediations/{proposal_id}", response_model=RemediationProposalDetail)
async def get_remediation_endpoint(
    proposal_id: str,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> RemediationProposalDetail:
    """Retrieve complete remediation proposal details."""
    detail = await get_proposal_detail(db, proposal_id)
    if detail is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Remediation proposal '{proposal_id}' not found",
        )
    return detail


@router.post("/remediations/{proposal_id}/submit", response_model=RemediationProposalDetail)
async def submit_remediation_endpoint(
    proposal_id: str,
    current_user: User = Depends(require_roles("admin", "sre", "engineer")),
    db: AsyncSession = Depends(get_db),
) -> RemediationProposalDetail:
    """Submit a DRAFT proposal for human approval."""
    prop = await _get_proposal_or_404(db, proposal_id)
    try:
        await submit_proposal(db, prop, actor=current_user)
    except ApprovalError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    detail = await get_proposal_detail(db, prop.id)
    assert detail is not None
    return detail


@router.post("/remediations/{proposal_id}/cancel", response_model=RemediationProposalDetail)
async def cancel_remediation_endpoint(
    proposal_id: str,
    current_user: User = Depends(require_roles("admin", "sre", "engineer")),
    db: AsyncSession = Depends(get_db),
) -> RemediationProposalDetail:
    """Cancel an unexecuted remediation proposal."""
    prop = await _get_proposal_or_404(db, proposal_id)
    try:
        await cancel_proposal(db, prop, actor=current_user)
    except ApprovalError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    detail = await get_proposal_detail(db, prop.id)
    assert detail is not None
    return detail


@router.post("/remediations/{proposal_id}/approve", response_model=RemediationProposalDetail)
async def approve_remediation_endpoint(
    proposal_id: str,
    payload: ApprovalDecisionRequest | None = None,
    current_user: User = Depends(require_roles("admin", "sre")),
    db: AsyncSession = Depends(get_db),
) -> RemediationProposalDetail:
    """Explicitly approve a PENDING_APPROVAL remediation proposal."""
    prop = await _get_proposal_or_404(db, proposal_id)
    req = payload or ApprovalDecisionRequest()
    try:
        await approve_proposal(db, prop, approver=current_user, reason=req.reason)
    except ApprovalError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    detail = await get_proposal_detail(db, prop.id)
    assert detail is not None
    return detail


@router.post("/remediations/{proposal_id}/reject", response_model=RemediationProposalDetail)
async def reject_remediation_endpoint(
    proposal_id: str,
    payload: ApprovalDecisionRequest,
    current_user: User = Depends(require_roles("admin", "sre")),
    db: AsyncSession = Depends(get_db),
) -> RemediationProposalDetail:
    """Reject a PENDING_APPROVAL remediation proposal with a reason."""
    prop = await _get_proposal_or_404(db, proposal_id)
    try:
        await reject_proposal(db, prop, approver=current_user, reason=payload.reason)
    except ApprovalError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    detail = await get_proposal_detail(db, prop.id)
    assert detail is not None
    return detail


@router.get(
    "/remediations/{proposal_id}/approvals",
    response_model=list[RemediationApprovalResponse],
)
async def list_proposal_approvals(
    proposal_id: str,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[RemediationApprovalResponse]:
    """List approval/rejection decisions for a proposal."""
    detail = await get_proposal_detail(db, proposal_id)
    if detail is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Remediation proposal '{proposal_id}' not found",
        )
    return detail.approvals


@router.post("/remediations/{proposal_id}/execute", response_model=RemediationExecutionResponse)
async def execute_remediation_endpoint(
    proposal_id: str,
    payload: ExecuteProposalRequest | None = None,
    current_user: User = Depends(require_roles("admin", "sre")),
    db: AsyncSession = Depends(get_db),
) -> RemediationExecutionResponse:
    """Execute an APPROVED remediation proposal against the synthetic simulator."""
    prop = await _get_proposal_or_404(db, proposal_id)
    req = payload or ExecuteProposalRequest()
    try:
        ex = await execute_proposal(
            db,
            prop,
            actor=current_user,
            idempotency_key=req.idempotency_key,
        )
    except PolicyViolationError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except (ExecutionError, ActionRegistryError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return RemediationExecutionResponse(
        id=ex.id,
        proposal_id=ex.proposal_id,
        idempotency_key=ex.idempotency_key,
        action_name=ex.action_name,
        target_service=ex.target_service,
        parameters=ex.parameters,
        previous_state=ex.previous_state,
        new_state=ex.new_state,
        status=ex.status,
        output_summary=ex.output_summary,
        error_message=ex.error_message,
        executed_by_id=ex.executed_by_id,
        started_at=ex.started_at,
        completed_at=ex.completed_at,
        duration_ms=ex.duration_ms,
    )


@router.get(
    "/remediations/{proposal_id}/executions",
    response_model=list[RemediationExecutionResponse],
)
async def list_proposal_executions(
    proposal_id: str,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[RemediationExecutionResponse]:
    """List execution records for a proposal."""
    detail = await get_proposal_detail(db, proposal_id)
    if detail is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Remediation proposal '{proposal_id}' not found",
        )
    return detail.executions


@router.get(
    "/remediations/{proposal_id}/executions/{execution_id}",
    response_model=RemediationExecutionResponse,
)
async def get_proposal_execution(
    proposal_id: str,
    execution_id: str,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> RemediationExecutionResponse:
    """Get a single execution record by ID."""
    ex = (
        await db.execute(
            select(RemediationExecution).where(
                RemediationExecution.id == execution_id,
                RemediationExecution.proposal_id == proposal_id,
            )
        )
    ).scalar_one_or_none()
    if ex is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Execution not found")
    return RemediationExecutionResponse(
        id=ex.id,
        proposal_id=ex.proposal_id,
        idempotency_key=ex.idempotency_key,
        action_name=ex.action_name,
        target_service=ex.target_service,
        parameters=ex.parameters,
        previous_state=ex.previous_state,
        new_state=ex.new_state,
        status=ex.status,
        output_summary=ex.output_summary,
        error_message=ex.error_message,
        executed_by_id=ex.executed_by_id,
        started_at=ex.started_at,
        completed_at=ex.completed_at,
        duration_ms=ex.duration_ms,
    )


@router.post("/remediations/{proposal_id}/rollback", response_model=RemediationRollbackResponse)
async def rollback_remediation_endpoint(
    proposal_id: str,
    current_user: User = Depends(require_roles("admin", "sre")),
    db: AsyncSession = Depends(get_db),
) -> RemediationRollbackResponse:
    """Roll back the latest execution of a rollback-capable remediation proposal."""
    prop = await _get_proposal_or_404(db, proposal_id)
    ex = (
        await db.execute(
            select(RemediationExecution)
            .where(RemediationExecution.proposal_id == prop.id)
            .order_by(RemediationExecution.started_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if ex is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No execution found to roll back",
        )
    try:
        rb = await rollback_execution(db, proposal=prop, execution=ex, actor=current_user)
    except RollbackError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return RemediationRollbackResponse(
        id=rb.id,
        execution_id=rb.execution_id,
        proposal_id=rb.proposal_id,
        rollback_action=rb.rollback_action,
        previous_state=rb.previous_state,
        restored_state=rb.restored_state,
        status=rb.status,
        message=rb.message,
        created_at=rb.created_at,
    )


@router.post("/remediations/{proposal_id}/verify", response_model=RecoveryVerificationResponse)
async def verify_remediation_endpoint(
    proposal_id: str,
    current_user: User = Depends(require_roles("admin", "sre", "engineer")),
    db: AsyncSession = Depends(get_db),
) -> RecoveryVerificationResponse:
    """Verify service recovery using fresh post-remediation telemetry."""
    prop = await _get_proposal_or_404(db, proposal_id)
    ex = (
        await db.execute(
            select(RemediationExecution)
            .where(RemediationExecution.proposal_id == prop.id)
            .order_by(RemediationExecution.started_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    required_obs = int(prop.verification_criteria.get("required_healthy_observations", 2))
    await verify_recovery(
        db,
        proposal=prop,
        execution=ex,
        actor=current_user,
        required_observations=required_obs,
    )
    detail = await get_proposal_detail(db, prop.id)
    assert detail is not None and detail.latest_verification is not None
    return detail.latest_verification


@router.get(
    "/remediations/{proposal_id}/verification",
    response_model=RecoveryVerificationResponse,
)
async def get_remediation_verification(
    proposal_id: str,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> RecoveryVerificationResponse:
    """Get the latest recovery verification result for a proposal."""
    detail = await get_proposal_detail(db, proposal_id)
    if detail is None or detail.latest_verification is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recovery verification not found for this proposal",
        )
    return detail.latest_verification


@router.get("/remediation/policies", response_model=list[RemediationPolicyResponse])
async def list_remediation_policies(
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[RemediationPolicyResponse]:
    """List configured remediation policies."""
    policies = await ensure_default_remediation_policies(db)
    return [
        RemediationPolicyResponse(
            id=p.id,
            name=p.name,
            action_name=p.action_name,
            enabled=p.enabled,
            require_approval=p.require_approval,
            prevent_self_approval=p.prevent_self_approval,
            allowed_roles=p.allowed_roles,
            max_executions_per_hour=p.max_executions_per_hour,
        )
        for p in policies
    ]


@router.put("/remediation/policies/{policy_id}", response_model=RemediationPolicyResponse)
async def update_remediation_policy(
    policy_id: str,
    payload: PolicyUpdateRequest,
    current_user: User = Depends(require_roles("admin", "sre")),
    db: AsyncSession = Depends(get_db),
) -> RemediationPolicyResponse:
    """Update a remediation policy."""
    pol = (
        await db.execute(select(RemediationPolicy).where(RemediationPolicy.id == policy_id))
    ).scalar_one_or_none()
    if pol is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Policy not found")
    updates = payload.model_dump(exclude_unset=True)
    for k, v in updates.items():
        setattr(pol, k, v)
    db.add(
        AuditLog(
            actor_id=current_user.id,
            action="remediation_policy.updated",
            resource_type="remediation_policy",
            resource_id=pol.id,
            details=updates,
        )
    )
    await db.flush()
    return RemediationPolicyResponse(
        id=pol.id,
        name=pol.name,
        action_name=pol.action_name,
        enabled=pol.enabled,
        require_approval=pol.require_approval,
        prevent_self_approval=pol.prevent_self_approval,
        allowed_roles=pol.allowed_roles,
        max_executions_per_hour=pol.max_executions_per_hour,
    )
