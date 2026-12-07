"""Policy engine enforcing allowlists, RBAC, rate limits, and approval gates."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.remediation.models import RemediationExecution, RemediationPolicy, RemediationProposal
from app.remediation.registry import ACTION_REGISTRY, get_registered_action


class PolicyViolationError(PermissionError):
    """Raised when a remediation operation violates an active policy."""


async def ensure_default_remediation_policies(db: AsyncSession) -> list[RemediationPolicy]:
    """Idempotently seed default policies, safe under concurrent worker startup."""
    existing = set(
        (await db.execute(select(RemediationPolicy.action_name))).scalars().all()
    )
    for action_name, action in ACTION_REGISTRY.items():
        if action_name not in existing:
            try:
                async with db.begin_nested():
                    pol = RemediationPolicy(
                        name=f"policy-{action_name.lower()}",
                        action_name=action_name,
                        enabled=action.executable,
                        require_approval=True,
                        prevent_self_approval=False,
                        allowed_roles=list(action.required_permissions),
                        max_executions_per_hour=5,
                    )
                    db.add(pol)
                    await db.flush()
            except IntegrityError:
                pass
    return list((await db.execute(select(RemediationPolicy))).scalars().all())


async def check_execution_policy(
    db: AsyncSession,
    *,
    proposal: RemediationProposal,
    actor: User,
) -> RemediationPolicy:
    """Independently enforce policy, allowlist, RBAC, and hourly execution limits."""
    action = get_registered_action(proposal.action_name)
    if not action.executable or proposal.risk_category == "CRITICAL":
        raise PolicyViolationError(
            f"Action '{proposal.action_name}' ({proposal.risk_category}) cannot execute "
            "automatically"
        )

    await ensure_default_remediation_policies(db)
    policy = (
        await db.execute(
            select(RemediationPolicy).where(RemediationPolicy.action_name == proposal.action_name)
        )
    ).scalar_one_or_none()
    if policy is None or not policy.enabled:
        raise PolicyViolationError(
            f"Policy for action '{proposal.action_name}' is disabled or missing"
        )

    user_roles = set(actor.role_names)
    if not user_roles.intersection(policy.allowed_roles):
        raise PolicyViolationError(
            f"User roles {sorted(user_roles)} lack permission {policy.allowed_roles}"
        )

    if policy.require_approval and proposal.status != "APPROVED":
        raise PolicyViolationError(
            f"Proposal must be APPROVED before execution (current status: {proposal.status})"
        )

    hour_ago = datetime.now(UTC) - timedelta(hours=1)
    recent_execs = int(
        (
            await db.execute(
                select(func.count())
                .select_from(RemediationExecution)
                .where(
                    RemediationExecution.action_name == proposal.action_name,
                    RemediationExecution.target_service == proposal.target_service,
                    RemediationExecution.started_at >= hour_ago,
                )
            )
        ).scalar_one()
    )
    if recent_execs >= policy.max_executions_per_hour:
        raise PolicyViolationError(
            f"Hourly execution limit ({policy.max_executions_per_hour}) reached for "
            f"'{proposal.action_name}' on '{proposal.target_service}'"
        )

    return policy
