"""Incident management service operations with audit logging."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.detection.models import Anomaly
from app.detection.schemas import AnomalyResponse
from app.incidents.lifecycle import validate_transition
from app.incidents.models import Incident, IncidentAnomaly, IncidentEvent, IncidentNote
from app.incidents.schemas import (
    IncidentDetailResponse,
    IncidentEventResponse,
    IncidentNoteResponse,
    IncidentOverviewStats,
    IncidentSummaryResponse,
)
from app.models.audit import AuditLog
from app.models.service import Service
from app.models.user import User


async def create_manual_incident(
    db: AsyncSession,
    *,
    title: str,
    description: str,
    service_name: str,
    signal_name: str,
    severity: str,
    is_simulated: bool,
    actor: User,
) -> Incident:
    """Create an incident manually and emit audit/timeline records."""
    svc = (
        await db.execute(select(Service).where(Service.name == service_name))
    ).scalar_one_or_none()
    if svc is None:
        svc = Service(
            name=service_name,
            environment="simulator" if is_simulated else "production",
            owner_team="platform",
            tier="tier-2",
            health_status="degraded",
            description="Registered via incident creation",
        )
        db.add(svc)
        await db.flush()

    now = datetime.now(UTC)
    dedup_key = f"{service_name}:{signal_name}:{is_simulated}"
    incident = Incident(
        title=title,
        description=description,
        service_id=svc.id,
        service_name=service_name,
        signal_name=signal_name,
        severity=severity,
        status="OPEN",
        dedup_key=dedup_key,
        first_detected_at=now,
        last_detected_at=now,
        correlation_metadata={"source": "manual"},
        is_simulated=is_simulated,
    )
    db.add(incident)
    await db.flush()

    db.add(
        IncidentEvent(
            incident_id=incident.id,
            event_type="incident_created",
            actor_id=actor.id,
            to_status="OPEN",
            message=f"Manually created by {actor.email}",
        )
    )
    db.add(
        AuditLog(
            actor_id=actor.id,
            action="incident.created",
            resource_type="incident",
            resource_id=incident.id,
            details={"service_name": service_name, "severity": severity},
        )
    )
    await db.flush()
    return incident


async def transition_incident_status(
    db: AsyncSession,
    incident: Incident,
    *,
    target_status: str,
    actor: User,
    reason: str = "",
    resolution_summary: str = "",
) -> Incident:
    """Validate and apply an incident lifecycle status transition."""
    validate_transition(incident.status, target_status)
    previous = incident.status
    now = datetime.now(UTC)

    incident.status = target_status
    if target_status == "ACKNOWLEDGED" and incident.acknowledged_at is None:
        incident.acknowledged_at = now
    elif target_status == "RESOLVED":
        if not resolution_summary.strip():
            raise ValueError("resolution_summary is required when resolving an incident")
        incident.resolved_at = now
        incident.resolution_summary = resolution_summary.strip()
    elif target_status == "CLOSED":
        incident.closed_at = now
    elif target_status == "OPEN":
        incident.resolved_at = None

    db.add(
        IncidentEvent(
            incident_id=incident.id,
            event_type="status_changed",
            actor_id=actor.id,
            from_status=previous,
            to_status=target_status,
            message=reason or f"Status changed from {previous} to {target_status}",
            payload={"resolution_summary": resolution_summary} if resolution_summary else {},
        )
    )
    db.add(
        AuditLog(
            actor_id=actor.id,
            action=f"incident.{target_status.lower()}",
            resource_type="incident",
            resource_id=incident.id,
            details={"from": previous, "to": target_status, "reason": reason},
        )
    )
    await db.flush()
    return incident


async def assign_incident(
    db: AsyncSession, incident: Incident, *, assignee: User, actor: User
) -> Incident:
    """Assign an incident to an existing user and record audit history."""
    incident.assigned_to_id = assignee.id
    db.add(
        IncidentEvent(
            incident_id=incident.id,
            event_type="incident_assigned",
            actor_id=actor.id,
            message=f"Assigned to {assignee.email}",
            payload={"assigned_to_id": assignee.id, "assigned_to_email": assignee.email},
        )
    )
    db.add(
        AuditLog(
            actor_id=actor.id,
            action="incident.assigned",
            resource_type="incident",
            resource_id=incident.id,
            details={"assigned_to_id": assignee.id},
        )
    )
    await db.flush()
    return incident


async def add_incident_note(
    db: AsyncSession, incident: Incident, *, content: str, actor: User
) -> IncidentNote:
    """Add an investigation note to an incident."""
    note = IncidentNote(
        incident_id=incident.id,
        author_id=actor.id,
        author_email=actor.email,
        content=content.strip(),
    )
    db.add(note)
    await db.flush()
    db.add(
        IncidentEvent(
            incident_id=incident.id,
            event_type="note_added",
            actor_id=actor.id,
            message=f"Investigation note added by {actor.email}",
            payload={"note_id": note.id},
        )
    )
    await db.flush()
    return note


async def get_incident_overview(db: AsyncSession) -> IncidentOverviewStats:
    """Compute live incident and recent anomaly counts from the database."""
    rows = (
        await db.execute(
            select(Incident.status, Incident.severity, func.count())
            .group_by(Incident.status, Incident.severity)
        )
    ).all()

    counts_by_status: dict[str, int] = {}
    critical_active = 0
    high_active = 0
    for st, sev, cnt in rows:
        counts_by_status[st] = counts_by_status.get(st, 0) + int(cnt)
        if st in {"OPEN", "ACKNOWLEDGED", "INVESTIGATING"}:
            if sev == "CRITICAL":
                critical_active += int(cnt)
            elif sev == "HIGH":
                high_active += int(cnt)

    open_cnt = counts_by_status.get("OPEN", 0)
    ack_cnt = counts_by_status.get("ACKNOWLEDGED", 0)
    inv_cnt = counts_by_status.get("INVESTIGATING", 0)
    res_cnt = counts_by_status.get("RESOLVED", 0)
    cls_cnt = counts_by_status.get("CLOSED", 0)

    recent_cutoff = datetime.now(UTC) - timedelta(hours=24)
    recent_anomalies = int(
        (
            await db.execute(
                select(func.count())
                .select_from(Anomaly)
                .where(Anomaly.detected_at >= recent_cutoff)
            )
        ).scalar_one()
    )

    return IncidentOverviewStats(
        total_active=open_cnt + ack_cnt + inv_cnt,
        open_count=open_cnt,
        acknowledged_count=ack_cnt,
        investigating_count=inv_cnt,
        resolved_count=res_cnt,
        closed_count=cls_cnt,
        critical_active=critical_active,
        high_active=high_active,
        recent_anomalies_count=recent_anomalies,
    )


async def build_incident_summaries(
    db: AsyncSession, incidents: list[Incident]
) -> list[IncidentSummaryResponse]:
    """Hydrate anomaly counts and assignee emails for a page of incidents."""
    if not incidents:
        return []
    inc_ids = [i.id for i in incidents]
    user_ids = {i.assigned_to_id for i in incidents if i.assigned_to_id}

    anom_rows = (
        await db.execute(
            select(IncidentAnomaly.incident_id, func.count())
            .where(IncidentAnomaly.incident_id.in_(inc_ids))
            .group_by(IncidentAnomaly.incident_id)
        )
    ).all()
    anom_map = {inc_id: int(cnt) for inc_id, cnt in anom_rows}

    email_map: dict[str, str] = {}
    if user_ids:
        u_rows = (
            await db.execute(select(User.id, User.email).where(User.id.in_(user_ids)))
        ).all()
        email_map = {uid: email for uid, email in u_rows}

    return [
        IncidentSummaryResponse(
            id=inc.id,
            title=inc.title,
            service_id=inc.service_id,
            service_name=inc.service_name,
            signal_name=inc.signal_name,
            severity=inc.severity,
            status=inc.status,
            assigned_to_id=inc.assigned_to_id,
            assigned_to_email=email_map.get(inc.assigned_to_id) if inc.assigned_to_id else None,
            anomaly_count=anom_map.get(inc.id, 0),
            first_detected_at=inc.first_detected_at,
            last_detected_at=inc.last_detected_at,
            updated_at=inc.updated_at,
            is_simulated=inc.is_simulated,
        )
        for inc in incidents
    ]


async def get_incident_detail(
    db: AsyncSession, incident_id: str
) -> IncidentDetailResponse | None:
    """Fetch complete incident details with linked anomalies, events, and notes."""
    inc = (
        await db.execute(select(Incident).where(Incident.id == incident_id))
    ).scalar_one_or_none()
    if inc is None:
        return None

    assigned_email: str | None = None
    if inc.assigned_to_id:
        assigned_email = (
            await db.execute(select(User.email).where(User.id == inc.assigned_to_id))
        ).scalar_one_or_none()

    anomalies = (
        await db.execute(
            select(Anomaly)
            .join(IncidentAnomaly, IncidentAnomaly.anomaly_id == Anomaly.id)
            .where(IncidentAnomaly.incident_id == inc.id)
            .order_by(Anomaly.detected_at.desc())
        )
    ).scalars().all()

    events = (
        await db.execute(
            select(IncidentEvent)
            .where(IncidentEvent.incident_id == inc.id)
            .order_by(IncidentEvent.created_at.desc())
        )
    ).scalars().all()

    notes = (
        await db.execute(
            select(IncidentNote)
            .where(IncidentNote.incident_id == inc.id)
            .order_by(IncidentNote.created_at.desc())
        )
    ).scalars().all()

    return IncidentDetailResponse(
        id=inc.id,
        title=inc.title,
        description=inc.description,
        service_id=inc.service_id,
        service_name=inc.service_name,
        signal_name=inc.signal_name,
        severity=inc.severity,
        status=inc.status,
        dedup_key=inc.dedup_key,
        assigned_to_id=inc.assigned_to_id,
        assigned_to_email=assigned_email,
        acknowledged_at=inc.acknowledged_at,
        resolved_at=inc.resolved_at,
        closed_at=inc.closed_at,
        resolution_summary=inc.resolution_summary,
        first_detected_at=inc.first_detected_at,
        last_detected_at=inc.last_detected_at,
        correlation_metadata=inc.correlation_metadata,
        is_simulated=inc.is_simulated,
        created_at=inc.created_at,
        updated_at=inc.updated_at,
        anomalies=[
            AnomalyResponse(
                id=a.id,
                service_id=a.service_id,
                service_name=a.service_name,
                metric_name=a.metric_name,
                detector_type=a.detector_type,
                observed_value=a.observed_value,
                expected_value=a.expected_value,
                deviation_magnitude=a.deviation_magnitude,
                severity=a.severity,
                confidence=a.confidence,
                confidence_rationale=a.confidence_rationale,
                detected_at=a.detected_at,
                evidence_refs=a.evidence_refs,
                detection_metadata=a.detection_metadata,
                is_simulated=a.is_simulated,
                incident_id=inc.id,
            )
            for a in anomalies
        ],
        events=[
            IncidentEventResponse(
                id=e.id,
                incident_id=e.incident_id,
                event_type=e.event_type,
                actor_id=e.actor_id,
                from_status=e.from_status,
                to_status=e.to_status,
                message=e.message,
                payload=e.payload,
                created_at=e.created_at,
            )
            for e in events
        ],
        notes=[
            IncidentNoteResponse(
                id=n.id,
                incident_id=n.incident_id,
                author_id=n.author_id,
                author_email=n.author_email,
                content=n.content,
                created_at=n.created_at,
            )
            for n in notes
        ],
    )
