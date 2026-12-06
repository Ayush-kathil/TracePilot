"""Remediation query and hydration service."""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.remediation.models import (
    RecoveryObservation,
    RecoveryVerification,
    RemediationApproval,
    RemediationExecution,
    RemediationExecutionEvent,
    RemediationProposal,
)
from app.remediation.schemas import (
    RecoveryObservationResponse,
    RecoveryVerificationResponse,
    RemediationApprovalResponse,
    RemediationEventResponse,
    RemediationExecutionResponse,
    RemediationProposalDetail,
    RemediationProposalSummary,
)
from app.schemas.common import PaginatedResponse


async def list_proposals(
    db: AsyncSession,
    *,
    incident_id: str | None = None,
    status_filter: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> PaginatedResponse[RemediationProposalSummary]:
    """List remediation proposals with optional incident/status filters and pagination."""
    stmt = select(RemediationProposal)
    count_stmt = select(func.count()).select_from(RemediationProposal)

    filters = []
    if incident_id:
        filters.append(RemediationProposal.incident_id == incident_id)
    if status_filter:
        filters.append(RemediationProposal.status == status_filter.upper())

    if filters:
        stmt = stmt.where(*filters)
        count_stmt = count_stmt.where(*filters)

    total = int((await db.execute(count_stmt)).scalar_one())
    rows = (
        await db.execute(
            stmt.order_by(RemediationProposal.created_at.desc()).limit(limit).offset(offset)
        )
    ).scalars().all()

    items = [
        RemediationProposalSummary(
            id=r.id,
            incident_id=r.incident_id,
            investigation_id=r.investigation_id,
            action_name=r.action_name,
            target_service=r.target_service,
            risk_category=r.risk_category,
            risk_score=r.risk_score,
            status=r.status,
            expires_at=r.expires_at,
            created_at=r.created_at,
            updated_at=r.updated_at,
        )
        for r in rows
    ]
    return PaginatedResponse[RemediationProposalSummary](
        items=items, total=total, limit=limit, offset=offset
    )


async def get_proposal_detail(
    db: AsyncSession, proposal_id: str
) -> RemediationProposalDetail | None:
    """Hydrate full remediation proposal with approvals, executions, events, and verification."""
    prop = (
        await db.execute(
            select(RemediationProposal).where(RemediationProposal.id == proposal_id)
        )
    ).scalar_one_or_none()
    if prop is None:
        return None

    approvals = (
        await db.execute(
            select(RemediationApproval)
            .where(RemediationApproval.proposal_id == prop.id)
            .order_by(RemediationApproval.decided_at.desc())
        )
    ).scalars().all()

    executions = (
        await db.execute(
            select(RemediationExecution)
            .where(RemediationExecution.proposal_id == prop.id)
            .order_by(RemediationExecution.started_at.desc())
        )
    ).scalars().all()

    events = (
        await db.execute(
            select(RemediationExecutionEvent)
            .where(RemediationExecutionEvent.proposal_id == prop.id)
            .order_by(RemediationExecutionEvent.created_at.desc())
        )
    ).scalars().all()

    latest_ver = (
        await db.execute(
            select(RecoveryVerification)
            .where(RecoveryVerification.proposal_id == prop.id)
            .order_by(RecoveryVerification.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()

    ver_resp: RecoveryVerificationResponse | None = None
    if latest_ver is not None:
        obs_rows = (
            await db.execute(
                select(RecoveryObservation)
                .where(RecoveryObservation.verification_id == latest_ver.id)
                .order_by(RecoveryObservation.observed_at.desc())
            )
        ).scalars().all()
        ver_resp = RecoveryVerificationResponse(
            id=latest_ver.id,
            proposal_id=latest_ver.proposal_id,
            execution_id=latest_ver.execution_id,
            service_name=latest_ver.service_name,
            status=latest_ver.status,
            baseline_metrics=latest_ver.baseline_metrics,
            post_metrics=latest_ver.post_metrics,
            healthy_observations=latest_ver.healthy_observations,
            required_observations=latest_ver.required_observations,
            evaluation_summary=latest_ver.evaluation_summary,
            verified_at=latest_ver.verified_at,
            observations=[
                RecoveryObservationResponse(
                    id=o.id,
                    metric_name=o.metric_name,
                    baseline_value=o.baseline_value,
                    observed_value=o.observed_value,
                    threshold=o.threshold,
                    passed=o.passed,
                    observed_at=o.observed_at,
                )
                for o in obs_rows
            ],
        )

    return RemediationProposalDetail(
        id=prop.id,
        incident_id=prop.incident_id,
        investigation_id=prop.investigation_id,
        action_name=prop.action_name,
        target_service=prop.target_service,
        risk_category=prop.risk_category,
        risk_score=prop.risk_score,
        status=prop.status,
        expires_at=prop.expires_at,
        created_at=prop.created_at,
        updated_at=prop.updated_at,
        parameters=prop.parameters,
        problem_description=prop.problem_description,
        expected_outcome=prop.expected_outcome,
        evidence_refs=prop.evidence_refs,
        risk_rationale=prop.risk_rationale,
        required_permissions=prop.required_permissions,
        preconditions=prop.preconditions,
        verification_criteria=prop.verification_criteria,
        rollback_strategy=prop.rollback_strategy,
        created_by_id=prop.created_by_id,
        approvals=[
            RemediationApprovalResponse(
                id=a.id,
                proposal_id=a.proposal_id,
                approver_id=a.approver_id,
                approver_email=a.approver_email,
                decision=a.decision,
                reason=a.reason,
                decided_at=a.decided_at,
            )
            for a in approvals
        ],
        executions=[
            RemediationExecutionResponse(
                id=e.id,
                proposal_id=e.proposal_id,
                idempotency_key=e.idempotency_key,
                action_name=e.action_name,
                target_service=e.target_service,
                parameters=e.parameters,
                previous_state=e.previous_state,
                new_state=e.new_state,
                status=e.status,
                output_summary=e.output_summary,
                error_message=e.error_message,
                executed_by_id=e.executed_by_id,
                started_at=e.started_at,
                completed_at=e.completed_at,
                duration_ms=e.duration_ms,
            )
            for e in executions
        ],
        events=[
            RemediationEventResponse(
                id=ev.id,
                proposal_id=ev.proposal_id,
                execution_id=ev.execution_id,
                event_type=ev.event_type,
                actor_id=ev.actor_id,
                message=ev.message,
                payload=ev.payload,
                created_at=ev.created_at,
            )
            for ev in events
        ],
        latest_verification=ver_resp,
    )
