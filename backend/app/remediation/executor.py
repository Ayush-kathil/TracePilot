"""Idempotent, policy-checked remediation execution engine."""

import time
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit import AuditLog
from app.models.user import User
from app.remediation.models import (
    RemediationExecution,
    RemediationExecutionEvent,
    RemediationProposal,
)
from app.remediation.policy import check_execution_policy
from app.remediation.registry import get_registered_action
from app.remediation.simulator_executor import SimulatorExecutionError, execute_simulated_action


class ExecutionError(ValueError):
    """Raised when a proposal cannot be executed."""


async def execute_proposal(
    db: AsyncSession,
    proposal: RemediationProposal,
    *,
    actor: User,
    idempotency_key: str | None = None,
) -> RemediationExecution:
    """Execute an approved proposal against the synthetic simulator idempotently."""
    idem_key = idempotency_key or f"exec-{proposal.id}"
    existing = (
        await db.execute(
            select(RemediationExecution).where(
                RemediationExecution.idempotency_key == idem_key
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    exp = (
        proposal.expires_at
        if proposal.expires_at.tzinfo
        else proposal.expires_at.replace(tzinfo=UTC)
    )
    if datetime.now(UTC) > exp:
        proposal.status = "EXPIRED"
        await db.flush()
        raise ExecutionError("Cannot execute an expired remediation proposal")

    await check_execution_policy(db, proposal=proposal, actor=actor)
    action = get_registered_action(proposal.action_name)

    proposal.status = "EXECUTING"
    execution = RemediationExecution(
        id=str(uuid.uuid4()),
        proposal_id=proposal.id,
        idempotency_key=idem_key,
        action_name=proposal.action_name,
        target_service=proposal.target_service,
        parameters=proposal.parameters,
        status="EXECUTING",
        executed_by_id=actor.id,
        started_at=datetime.now(UTC),
    )
    db.add(execution)
    db.add(
        RemediationExecutionEvent(
            proposal_id=proposal.id,
            execution_id=execution.id,
            event_type="execution_started",
            actor_id=actor.id,
            message=f"Executing '{proposal.action_name}' on '{proposal.target_service}'",
        )
    )
    await db.flush()

    t0 = time.perf_counter()
    try:
        prev_state, new_state, summary = await execute_simulated_action(
            action_name=proposal.action_name,
            target_service=proposal.target_service,
            parameters=proposal.parameters,
            timeout_seconds=action.timeout_seconds,
            db=db,
        )
        execution.previous_state = prev_state
        execution.new_state = new_state
        execution.status = "SUCCEEDED"
        execution.output_summary = summary
        execution.completed_at = datetime.now(UTC)
        execution.duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        proposal.status = "SUCCEEDED"

        db.add(
            RemediationExecutionEvent(
                proposal_id=proposal.id,
                execution_id=execution.id,
                event_type="execution_succeeded",
                actor_id=actor.id,
                message=summary,
            )
        )
    except SimulatorExecutionError as exc:
        from app.otlp.metrics import REMEDIATION_FAILURES_TOTAL

        REMEDIATION_FAILURES_TOTAL.inc()
        execution.status = "FAILED"
        execution.error_message = str(exc)
        execution.completed_at = datetime.now(UTC)
        execution.duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        proposal.status = "FAILED"

        db.add(
            RemediationExecutionEvent(
                proposal_id=proposal.id,
                execution_id=execution.id,
                event_type="execution_failed",
                actor_id=actor.id,
                message=str(exc),
            )
        )

    db.add(
        AuditLog(
            actor_id=actor.id,
            action=f"remediation.execution_{execution.status.lower()}",
            resource_type="remediation_execution",
            resource_id=execution.id,
            details={"proposal_id": proposal.id, "action_name": proposal.action_name},
        )
    )
    await db.flush()
    return execution
