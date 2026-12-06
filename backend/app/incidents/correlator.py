"""Deterministic anomaly-to-incident correlation, deduplication, and reopening."""

from datetime import UTC, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.detection.models import Anomaly
from app.incidents.lifecycle import map_anomaly_to_incident_severity, max_severity
from app.incidents.models import Incident, IncidentAnomaly, IncidentEvent

ACTIVE_STATUSES = ("OPEN", "ACKNOWLEDGED", "INVESTIGATING")


async def correlate_anomaly_to_incident(
    db: AsyncSession,
    anomaly: Anomaly,
    *,
    correlation_window_minutes: int = 30,
    reopen_window_minutes: int = 15,
) -> tuple[Incident, bool]:
    """Group an anomaly into an active incident, reopen a recently resolved one, or create new."""
    dedup_key = f"{anomaly.service_name}:{anomaly.metric_name}:{anomaly.is_simulated}"
    now = (
        anomaly.detected_at
        if anomaly.detected_at.tzinfo
        else anomaly.detected_at.replace(tzinfo=UTC)
    )
    corr_cutoff = now - timedelta(minutes=correlation_window_minutes)
    reopen_cutoff = now - timedelta(minutes=reopen_window_minutes)
    inc_severity = map_anomaly_to_incident_severity(anomaly.severity)

    # 1. Check for an active incident with the same service+signal within the correlation window
    active_stmt = (
        select(Incident)
        .where(
            Incident.dedup_key == dedup_key,
            Incident.status.in_(ACTIVE_STATUSES),
            Incident.last_detected_at >= corr_cutoff,
        )
        .order_by(Incident.last_detected_at.desc())
        .limit(1)
    )
    active = (await db.execute(active_stmt)).scalar_one_or_none()

    if active is not None:
        db.add(IncidentAnomaly(incident_id=active.id, anomaly_id=anomaly.id))
        active.last_detected_at = now
        new_sev = max_severity(active.severity, inc_severity)
        sev_changed = new_sev != active.severity
        active.severity = new_sev
        db.add(
            IncidentEvent(
                incident_id=active.id,
                event_type="anomaly_correlated",
                message=(
                    f"Correlated {anomaly.detector_type} anomaly on {anomaly.metric_name} "
                    f"(observed={anomaly.observed_value}, severity={anomaly.severity})"
                ),
                payload={
                    "anomaly_id": anomaly.id,
                    "detector_type": anomaly.detector_type,
                    "severity_escalated": sev_changed,
                },
            )
        )
        await db.flush()
        return active, False

    # 2. Check for a recently resolved incident to reopen
    resolved_stmt = (
        select(Incident)
        .where(
            Incident.dedup_key == dedup_key,
            Incident.status == "RESOLVED",
            Incident.resolved_at.is_not(None),
            Incident.resolved_at >= reopen_cutoff,
        )
        .order_by(Incident.resolved_at.desc())
        .limit(1)
    )
    resolved_inc = (await db.execute(resolved_stmt)).scalar_one_or_none()

    if resolved_inc is not None:
        resolved_inc.status = "OPEN"
        resolved_inc.resolved_at = None
        resolved_inc.last_detected_at = now
        resolved_inc.severity = max_severity(resolved_inc.severity, inc_severity)
        db.add(IncidentAnomaly(incident_id=resolved_inc.id, anomaly_id=anomaly.id))
        db.add(
            IncidentEvent(
                incident_id=resolved_inc.id,
                event_type="incident_reopened",
                from_status="RESOLVED",
                to_status="OPEN",
                message=(
                    f"Reopened due to recurring {anomaly.detector_type} anomaly on "
                    f"{anomaly.metric_name}"
                ),
                payload={"anomaly_id": anomaly.id},
            )
        )
        await db.flush()
        return resolved_inc, False

    # 3. Create a new incident
    incident = Incident(
        title=f"{anomaly.service_name}: {anomaly.metric_name} anomaly ({anomaly.severity})",
        description=(
            f"Detected via {anomaly.detector_type}: observed {anomaly.observed_value} "
            f"vs expected {anomaly.expected_value}. {anomaly.confidence_rationale}"
        ),
        service_id=anomaly.service_id,
        service_name=anomaly.service_name,
        signal_name=anomaly.metric_name,
        severity=inc_severity,
        status="OPEN",
        dedup_key=dedup_key,
        first_detected_at=now,
        last_detected_at=now,
        correlation_metadata={
            "grouping_rule": "service_name + metric_name + is_simulated",
            "correlation_window_minutes": correlation_window_minutes,
        },
        is_simulated=anomaly.is_simulated,
    )
    db.add(incident)
    await db.flush()

    db.add(IncidentAnomaly(incident_id=incident.id, anomaly_id=anomaly.id))
    db.add(
        IncidentEvent(
            incident_id=incident.id,
            event_type="incident_created",
            to_status="OPEN",
            message=(
                f"Incident created from {anomaly.detector_type} anomaly on {anomaly.metric_name}"
            ),
            payload={"anomaly_id": anomaly.id, "severity": inc_severity},
        )
    )
    await db.flush()
    return incident, True
