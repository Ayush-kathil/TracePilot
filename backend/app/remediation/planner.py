"""Evidence-grounded remediation proposal planner."""

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.incidents.models import Incident, IncidentAnomaly
from app.investigation.models import (
    Investigation,
    InvestigationEvidence,
    InvestigationRootCause,
)
from app.remediation.models import RemediationProposal
from app.remediation.registry import (
    ActionRegistryError,
    get_registered_action,
    validate_action_parameters,
)
from app.remediation.risk import assess_remediation_risk


def _select_action_for_signal(
    *,
    signal_name: str,
    affected_component: str,
    confidence_category: str,
) -> tuple[str, str, dict[str, Any], str]:
    """Deterministically map validated investigation context to an allowlisted action."""
    if confidence_category == "INSUFFICIENT_EVIDENCE":
        return (
            "MANUAL_INTERVENTION_REQUIRED",
            affected_component,
            {},
            "Evidence is insufficient for automated remediation; manual inspection required.",
        )
    if signal_name == "http_request_duration_ms":
        return (
            "RESTART_SERVICE",
            affected_component,
            {"grace_period_seconds": 5},
            f"Restart simulated '{affected_component}' to clear stalled workers and normalize "
            "latency.",
        )
    if signal_name == "error_rate":
        return (
            "RESTORE_SIMULATED_CONFIGURATION",
            affected_component,
            {"config_version": "last-known-good"},
            f"Restore safe configuration on '{affected_component}' to eliminate HTTP 5xx errors.",
        )
    if signal_name == "memory_usage_bytes":
        return (
            "RESTART_SERVICE",
            affected_component,
            {"grace_period_seconds": 5},
            f"Restart '{affected_component}' to reclaim leaked heap memory.",
        )
    if signal_name == "database_connection_count":
        return (
            "RESET_SIMULATED_FAILURE",
            affected_component,
            {"scenario_name": "db_connection_exhaustion"},
            f"Reset simulated database connection exhaustion on '{affected_component}'.",
        )
    if signal_name in {"http_requests_total", "cpu_usage_percent"}:
        return (
            "REDUCE_SIMULATED_TRAFFIC",
            affected_component,
            {"rate_limit_rps": 60},
            f"Throttle synthetic traffic on '{affected_component}' to relieve CPU/load.",
        )
    return (
        "RESTART_SERVICE",
        affected_component,
        {"grace_period_seconds": 5},
        f"Controlled restart of '{affected_component}' to restore normal operation.",
    )


async def generate_remediation_proposal(
    db: AsyncSession,
    *,
    incident: Incident,
    investigation: Investigation | None = None,
    requested_action: str | None = None,
    requested_service: str | None = None,
    parameters: dict[str, Any] | None = None,
    expires_in_minutes: int = 60,
    actor_id: str | None = None,
    auto_submit: bool = True,
) -> RemediationProposal:
    """Create a validated, risk-assessed RemediationProposal grounded in real evidence."""
    evidence_ids: list[str] = []
    confidence_score = 0.5
    confidence_category = "MEDIUM"
    affected_component = incident.service_name

    if investigation is not None:
        ev_rows = (
            await db.execute(
                select(InvestigationEvidence.id)
                .where(InvestigationEvidence.investigation_id == investigation.id)
                .limit(20)
            )
        ).scalars().all()
        evidence_ids = list(ev_rows)

        top_rc = (
            await db.execute(
                select(InvestigationRootCause)
                .where(InvestigationRootCause.investigation_id == investigation.id)
                .order_by(InvestigationRootCause.rank.asc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if top_rc is not None:
            confidence_score = top_rc.confidence_score
            confidence_category = top_rc.confidence_category
            affected_component = top_rc.affected_component or incident.service_name
    else:
        anom_ids = (
            await db.execute(
                select(IncidentAnomaly.anomaly_id)
                .where(IncidentAnomaly.incident_id == incident.id)
                .limit(20)
            )
        ).scalars().all()
        evidence_ids = list(anom_ids)

    if requested_action:
        action_name = requested_action
        target_service = requested_service or affected_component
        cleaned_params = validate_action_parameters(action_name, parameters or {})
        expected_outcome = f"Execute '{action_name}' on '{target_service}' and verify recovery."
    else:
        action_name, target_service, default_params, expected_outcome = _select_action_for_signal(
            signal_name=incident.signal_name,
            affected_component=requested_service or affected_component,
            confidence_category=confidence_category,
        )
        selected_params = parameters if parameters is not None and parameters != {} else default_params
        cleaned_params = validate_action_parameters(action_name, selected_params)

    if not evidence_ids and action_name not in {
        "MANUAL_INTERVENTION_REQUIRED",
        "NO_ACTION_REQUIRED",
    }:
        raise ActionRegistryError(
            "Cannot generate executable remediation proposal without verified evidence references"
        )

    action = get_registered_action(action_name)
    prior_failures = int(
        (
            await db.execute(
                select(func.count())
                .select_from(RemediationProposal)
                .where(
                    RemediationProposal.incident_id == incident.id,
                    RemediationProposal.status.in_(("FAILED", "VERIFICATION_FAILED")),
                )
            )
        ).scalar_one()
    )

    risk = assess_remediation_risk(
        action_name=action_name,
        incident_severity=incident.severity,
        evidence_confidence=confidence_score,
        prior_failed_attempts=prior_failures,
    )

    now = datetime.now(UTC)
    proposal = RemediationProposal(
        incident_id=incident.id,
        investigation_id=investigation.id if investigation else None,
        action_name=action_name,
        target_service=target_service,
        parameters=cleaned_params,
        problem_description=incident.description or incident.title,
        expected_outcome=expected_outcome,
        evidence_refs=evidence_ids,
        risk_category=risk.risk_category,
        risk_score=risk.risk_score,
        risk_rationale=risk.rationale,
        required_permissions=list(action.required_permissions),
        preconditions=[
            f"Target service '{target_service}' is registered in simulator",
            "Proposal status is APPROVED and not expired",
        ],
        verification_criteria={
            "metrics": list(action.verification_metrics),
            "required_healthy_observations": 2,
        },
        rollback_strategy=action.rollback_strategy,
        status="PENDING_APPROVAL" if auto_submit else "DRAFT",
        created_by_id=actor_id,
        expires_at=now + timedelta(minutes=expires_in_minutes),
    )
    db.add(proposal)
    await db.flush()
    return proposal
