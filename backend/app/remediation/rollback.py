"""Controlled rollback manager for rollback-capable remediation executions."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit import AuditLog
from app.models.user import User
from app.remediation.models import (
    RemediationExecution,
    RemediationExecutionEvent,
    RemediationProposal,
    RemediationRollback,
)
from app.remediation.registry import get_registered_action
from app.remediation.simulator_executor import SimulatorExecutionError, execute_simulated_rollback


class RollbackError(ValueError):
    """Raised when an execution does not support rollback or rollback fails."""


async def rollback_execution(
    db: AsyncSession,
    *,
    proposal: RemediationProposal,
    execution: RemediationExecution,
    actor: User,
) -> RemediationRollback:
    """Execute a registered rollback handler for a previous remediation execution."""
    action = get_registered_action(execution.action_name)
    if action.rollback_action is None:
        raise RollbackError(
            f"Action '{execution.action_name}' does not have a registered rollback handler"
        )

    try:
        restored, msg = await execute_simulated_rollback(
            rollback_action=action.rollback_action,
            target_service=execution.target_service,
            previous_state=execution.previous_state,
            db=db,
        )
        rb_status = "SUCCEEDED"
        proposal.status = "ROLLED_BACK"
        execution.status = "ROLLED_BACK"
    except SimulatorExecutionError as exc:
        restored = {}
        msg = str(exc)
        rb_status = "FAILED"

    rb = RemediationRollback(
        execution_id=execution.id,
        proposal_id=proposal.id,
        rollback_action=action.rollback_action,
        previous_state=execution.previous_state,
        restored_state=restored,
        status=rb_status,
        message=msg,
        executed_by_id=actor.id,
    )
    db.add(rb)
    db.add(
        RemediationExecutionEvent(
            proposal_id=proposal.id,
            execution_id=execution.id,
            event_type=f"rollback_{rb_status.lower()}",
            actor_id=actor.id,
            message=msg,
        )
    )
    db.add(
        AuditLog(
            actor_id=actor.id,
            action=f"remediation.rollback_{rb_status.lower()}",
            resource_type="remediation_rollback",
            resource_id=rb.id,
            details={"execution_id": execution.id, "rollback_action": action.rollback_action},
        )
    )
    await db.flush()
    return rb
