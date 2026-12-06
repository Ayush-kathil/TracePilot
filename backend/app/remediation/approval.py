"""Human approval workflow with expiration, RBAC, and replay protection."""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit import AuditLog
from app.models.user import User
from app.remediation.models import (
    RemediationApproval,
    RemediationExecutionEvent,
    RemediationPolicy,
    RemediationProposal,
)
from app.remediation.policy import ensure_default_remediation_policies


class ApprovalError(ValueError):
    """Raised when an approval state transition or authorization check fails."""


def _ensure_not_expired(proposal: RemediationProposal) -> None:
    exp = (
        proposal.expires_at
        if proposal.expires_at.tzinfo
        else proposal.expires_at.replace(tzinfo=UTC)
    )
    if datetime.now(UTC) > exp:
        proposal.status = "EXPIRED"
        raise ApprovalError("Remediation proposal has expired")


async def submit_proposal(
    db: AsyncSession, proposal: RemediationProposal, *, actor: User
) -> RemediationProposal:
    """Submit a DRAFT proposal for human approval."""
    if proposal.status != "DRAFT":
        raise ApprovalError(f"Only DRAFT proposals can be submitted (current: {proposal.status})")
    _ensure_not_expired(proposal)
    proposal.status = "PENDING_APPROVAL"
    db.add(
        RemediationExecutionEvent(
            proposal_id=proposal.id,
            event_type="proposal_submitted",
            actor_id=actor.id,
            message=f"Submitted for approval by {actor.email}",
        )
    )
    await db.flush()
    return proposal


async def approve_proposal(
    db: AsyncSession,
    proposal: RemediationProposal,
    *,
    approver: User,
    reason: str = "",
) -> RemediationApproval:
    """Approve a PENDING_APPROVAL proposal after enforcing RBAC and replay checks."""
    if proposal.status != "PENDING_APPROVAL":
        raise ApprovalError(
            f"Proposal must be PENDING_APPROVAL to approve (current: {proposal.status})"
        )
    _ensure_not_expired(proposal)

    await ensure_default_remediation_policies(db)
    policy = (
        await db.execute(
            select(RemediationPolicy).where(RemediationPolicy.action_name == proposal.action_name)
        )
    ).scalar_one_or_none()

    if policy is not None:
        if policy.prevent_self_approval and proposal.created_by_id == approver.id:
            raise ApprovalError("Self-approval is prohibited by remediation policy")
        if not set(approver.role_names).intersection(policy.allowed_roles):
            raise ApprovalError("Approver lacks required role for this remediation action")

    existing = (
        await db.execute(
            select(RemediationApproval).where(
                RemediationApproval.proposal_id == proposal.id,
                RemediationApproval.approver_id == approver.id,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise ApprovalError("Approver has already recorded a decision for this proposal")

    approval = RemediationApproval(
        proposal_id=proposal.id,
        approver_id=approver.id,
        approver_email=approver.email,
        decision="APPROVED",
        reason=reason.strip(),
    )
    db.add(approval)
    proposal.status = "APPROVED"

    db.add(
        RemediationExecutionEvent(
            proposal_id=proposal.id,
            event_type="proposal_approved",
            actor_id=approver.id,
            message=f"Approved by {approver.email}" + (f": {reason}" if reason else ""),
        )
    )
    db.add(
        AuditLog(
            actor_id=approver.id,
            action="remediation.approved",
            resource_type="remediation_proposal",
            resource_id=proposal.id,
            details={"action_name": proposal.action_name, "reason": reason},
        )
    )
    await db.flush()
    return approval


async def reject_proposal(
    db: AsyncSession,
    proposal: RemediationProposal,
    *,
    approver: User,
    reason: str,
) -> RemediationApproval:
    """Reject a PENDING_APPROVAL proposal with a mandatory reason."""
    if proposal.status != "PENDING_APPROVAL":
        raise ApprovalError(
            f"Proposal must be PENDING_APPROVAL to reject (current: {proposal.status})"
        )
    if not reason.strip():
        raise ApprovalError("A rejection reason is required")

    approval = RemediationApproval(
        proposal_id=proposal.id,
        approver_id=approver.id,
        approver_email=approver.email,
        decision="REJECTED",
        reason=reason.strip(),
    )
    db.add(approval)
    proposal.status = "REJECTED"

    db.add(
        RemediationExecutionEvent(
            proposal_id=proposal.id,
            event_type="proposal_rejected",
            actor_id=approver.id,
            message=f"Rejected by {approver.email}: {reason.strip()}",
        )
    )
    db.add(
        AuditLog(
            actor_id=approver.id,
            action="remediation.rejected",
            resource_type="remediation_proposal",
            resource_id=proposal.id,
            details={"reason": reason.strip()},
        )
    )
    await db.flush()
    return approval


async def cancel_proposal(
    db: AsyncSession, proposal: RemediationProposal, *, actor: User
) -> RemediationProposal:
    """Cancel an unexecuted proposal."""
    if proposal.status not in {"DRAFT", "PENDING_APPROVAL", "APPROVED"}:
        raise ApprovalError(f"Cannot cancel proposal in '{proposal.status}' status")
    proposal.status = "CANCELLED"
    db.add(
        RemediationExecutionEvent(
            proposal_id=proposal.id,
            event_type="proposal_cancelled",
            actor_id=actor.id,
            message=f"Cancelled by {actor.email}",
        )
    )
    db.add(
        AuditLog(
            actor_id=actor.id,
            action="remediation.cancelled",
            resource_type="remediation_proposal",
            resource_id=proposal.id,
        )
    )
    await db.flush()
    return proposal
