"""Evidence-based post-remediation recovery verification engine."""

import statistics
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.incidents.lifecycle import InvalidIncidentTransitionError
from app.incidents.models import Incident
from app.incidents.service import transition_incident_status
from app.models.audit import AuditLog
from app.models.user import User
from app.remediation.models import (
    RecoveryObservation,
    RecoveryVerification,
    RemediationExecution,
    RemediationExecutionEvent,
    RemediationProposal,
)
from app.telemetry.models import MetricPoint

HEALTHY_THRESHOLDS: dict[str, float] = {
    "http_request_duration_ms": 200.0,
    "error_rate": 0.05,
    "cpu_usage_percent": 75.0,
    "memory_usage_bytes": 400_000_000.0,
    "database_connection_count": 80.0,
    "http_requests_total": 180.0,
}


async def verify_recovery(
    db: AsyncSession,
    *,
    proposal: RemediationProposal,
    execution: RemediationExecution | None,
    actor: User,
    required_observations: int = 2,
) -> RecoveryVerification:
    """Compare post-remediation telemetry vs baseline and resolve incident only if recovered."""
    now = datetime.now(UTC)
    ref_time = execution.started_at if execution else now
    if ref_time.tzinfo is None:
        ref_time = ref_time.replace(tzinfo=UTC)

    baseline_cutoff = ref_time - timedelta(minutes=60)
    criteria_metrics: list[str] = list(
        proposal.verification_criteria.get("metrics", ["http_request_duration_ms", "error_rate"])
    )

    baseline_summary: dict[str, float] = {}
    post_summary: dict[str, float] = {}
    observations: list[RecoveryObservation] = []
    passed_count = 0
    total_checked = 0

    for metric_name in criteria_metrics:
        threshold = HEALTHY_THRESHOLDS.get(metric_name, 100.0)
        base_pts = (
            await db.execute(
                select(MetricPoint.value)
                .where(
                    MetricPoint.service_name == proposal.target_service,
                    MetricPoint.metric_name == metric_name,
                    MetricPoint.timestamp >= baseline_cutoff,
                    MetricPoint.timestamp < ref_time,
                )
                .order_by(MetricPoint.timestamp.desc())
                .limit(20)
            )
        ).scalars().all()
        base_val = round(statistics.fmean(base_pts), 4) if base_pts else None
        if base_val is not None:
            baseline_summary[metric_name] = base_val

        post_pts = list(
            (
                await db.execute(
                    select(MetricPoint)
                    .where(
                        MetricPoint.service_name == proposal.target_service,
                        MetricPoint.metric_name == metric_name,
                        MetricPoint.timestamp >= ref_time,
                    )
                    .order_by(MetricPoint.timestamp.desc())
                    .limit(required_observations)
                )
            ).scalars().all()
        )
        if not post_pts:
            continue

        post_val = round(statistics.fmean([p.value for p in post_pts]), 4)
        post_summary[metric_name] = post_val

        for pt in post_pts:
            total_checked += 1
            passed = pt.value <= threshold
            if passed:
                passed_count += 1
            observations.append(
                RecoveryObservation(
                    metric_name=metric_name,
                    baseline_value=base_val,
                    observed_value=pt.value,
                    threshold=threshold,
                    passed=passed,
                    observed_at=pt.timestamp,
                )
            )

    if total_checked == 0:
        ver_status = "INCONCLUSIVE"
        summary = (
            f"No post-remediation telemetry observed for '{proposal.target_service}'; "
            "cannot confirm recovery."
        )
    elif passed_count >= required_observations and passed_count == total_checked:
        ver_status = "RECOVERED"
        summary = (
            f"Verified recovery on '{proposal.target_service}': "
            f"{passed_count}/{total_checked} observations within healthy thresholds."
        )
    elif passed_count > 0:
        ver_status = "PARTIALLY_RECOVERED"
        summary = (
            f"Partial recovery on '{proposal.target_service}': "
            f"{passed_count}/{total_checked} observations within healthy thresholds."
        )
    else:
        ver_status = "NOT_RECOVERED"
        summary = (
            f"Recovery failed on '{proposal.target_service}': "
            f"0/{total_checked} observations within healthy thresholds."
        )
        proposal.status = "VERIFICATION_FAILED"

    verification = RecoveryVerification(
        proposal_id=proposal.id,
        execution_id=execution.id if execution else None,
        service_name=proposal.target_service,
        status=ver_status,
        baseline_metrics=baseline_summary,
        post_metrics=post_summary,
        healthy_observations=passed_count,
        required_observations=required_observations,
        evaluation_summary=summary,
        verified_at=now,
    )
    db.add(verification)
    await db.flush()

    for obs in observations:
        obs.verification_id = verification.id
        db.add(obs)

    db.add(
        RemediationExecutionEvent(
            proposal_id=proposal.id,
            execution_id=execution.id if execution else None,
            event_type=f"verification_{ver_status.lower()}",
            actor_id=actor.id,
            message=summary,
        )
    )
    db.add(
        AuditLog(
            actor_id=actor.id,
            action=f"remediation.verification_{ver_status.lower()}",
            resource_type="recovery_verification",
            resource_id=verification.id,
            details={"proposal_id": proposal.id, "passed": passed_count, "total": total_checked},
        )
    )

    # Resolve incident ONLY when verification is RECOVERED
    if ver_status == "RECOVERED":
        inc = (
            await db.execute(select(Incident).where(Incident.id == proposal.incident_id))
        ).scalar_one_or_none()
        if inc is not None and inc.status in {"OPEN", "ACKNOWLEDGED", "INVESTIGATING"}:
            try:
                await transition_incident_status(
                    db,
                    inc,
                    target_status="RESOLVED",
                    actor=actor,
                    reason=f"Resolved via verified remediation {proposal.id}",
                    resolution_summary=summary,
                )
            except InvalidIncidentTransitionError:
                pass

    await db.flush()
    return verification
