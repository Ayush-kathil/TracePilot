"""Detection execution, anomaly query, and rule configuration endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_roles
from app.db.session import get_db
from app.detection.engine import run_detection_cycle
from app.detection.models import Anomaly, DetectionRule
from app.detection.schemas import (
    AnomalyResponse,
    DetectionExecutionResponse,
    DetectionRuleResponse,
    DetectionRuleUpdate,
    DetectionRunRequest,
)
from app.incidents.models import IncidentAnomaly
from app.models.audit import AuditLog
from app.models.user import User
from app.schemas.common import PaginatedResponse

router = APIRouter(tags=["detection"])


def _to_anomaly_response(a: Anomaly, incident_id: str | None = None) -> AnomalyResponse:
    return AnomalyResponse(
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
        incident_id=incident_id,
    )


@router.get("/detections", response_model=PaginatedResponse[AnomalyResponse])
async def list_detections(
    service_name: str | None = Query(default=None),
    metric_name: str | None = Query(default=None),
    detector_type: str | None = Query(default=None),
    severity: str | None = Query(default=None),
    is_simulated: bool | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[AnomalyResponse]:
    """List detected anomalies with filtering and pagination."""
    stmt = select(Anomaly)
    count_stmt = select(func.count()).select_from(Anomaly)

    filters = []
    if service_name:
        filters.append(Anomaly.service_name == service_name)
    if metric_name:
        filters.append(Anomaly.metric_name == metric_name)
    if detector_type:
        filters.append(Anomaly.detector_type == detector_type)
    if severity:
        filters.append(Anomaly.severity == severity.upper())
    if is_simulated is not None:
        filters.append(Anomaly.is_simulated == is_simulated)

    if filters:
        stmt = stmt.where(*filters)
        count_stmt = count_stmt.where(*filters)

    total = int((await db.execute(count_stmt)).scalar_one())
    rows = list(
        (
            await db.execute(
                stmt.order_by(Anomaly.detected_at.desc()).limit(limit).offset(offset)
            )
        ).scalars().all()
    )

    inc_map: dict[str, str] = {}
    if rows:
        links = (
            await db.execute(
                select(IncidentAnomaly.anomaly_id, IncidentAnomaly.incident_id).where(
                    IncidentAnomaly.anomaly_id.in_([r.id for r in rows])
                )
            )
        ).all()
        inc_map = {aid: iid for aid, iid in links}

    return PaginatedResponse[AnomalyResponse](
        items=[_to_anomaly_response(r, inc_map.get(r.id)) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/detections/{detection_id}", response_model=AnomalyResponse)
async def get_detection(
    detection_id: str,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AnomalyResponse:
    """Retrieve a single anomaly detection record by ID."""
    anomaly = (
        await db.execute(select(Anomaly).where(Anomaly.id == detection_id))
    ).scalar_one_or_none()
    if anomaly is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Detection '{detection_id}' not found",
        )
    inc_id = (
        await db.execute(
            select(IncidentAnomaly.incident_id).where(
                IncidentAnomaly.anomaly_id == anomaly.id
            )
        )
    ).scalar_one_or_none()
    return _to_anomaly_response(anomaly, inc_id)


@router.post("/detection/run", response_model=DetectionExecutionResponse)
async def trigger_detection_run(
    payload: DetectionRunRequest | None = None,
    current_user: User = Depends(require_roles("admin", "sre", "engineer")),
    db: AsyncSession = Depends(get_db),
) -> DetectionExecutionResponse:
    """Execute an on-demand anomaly detection cycle over recent telemetry."""
    req = payload or DetectionRunRequest()
    execution = await run_detection_cycle(
        db,
        trigger="manual",
        service_name=req.service_name,
        include_simulated=req.include_simulated,
        lookback_minutes=req.lookback_minutes,
    )
    db.add(
        AuditLog(
            actor_id=current_user.id,
            action="detection.run",
            resource_type="detection_execution",
            resource_id=execution.id,
            details={
                "anomalies_created": execution.anomalies_created,
                "incidents_affected": execution.incidents_affected,
            },
        )
    )
    return DetectionExecutionResponse(
        id=execution.id,
        trigger=execution.trigger,
        include_simulated=execution.include_simulated,
        services_scanned=execution.services_scanned,
        rules_evaluated=execution.rules_evaluated,
        anomalies_created=execution.anomalies_created,
        incidents_affected=execution.incidents_affected,
        errors_count=execution.errors_count,
        duration_ms=execution.duration_ms,
        started_at=execution.started_at,
        completed_at=execution.completed_at,
    )


@router.get("/detection/rules", response_model=list[DetectionRuleResponse])
async def list_detection_rules(
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[DetectionRuleResponse]:
    """List all configured anomaly detection rules."""
    rows = (
        await db.execute(select(DetectionRule).order_by(DetectionRule.name.asc()))
    ).scalars().all()
    return [
        DetectionRuleResponse(
            id=r.id,
            name=r.name,
            service_name=r.service_name,
            metric_name=r.metric_name,
            detector_type=r.detector_type,
            enabled=r.enabled,
            warning_threshold=r.warning_threshold,
            critical_threshold=r.critical_threshold,
            z_score_threshold=r.z_score_threshold,
            mad_threshold=r.mad_threshold,
            ewma_alpha=r.ewma_alpha,
            ewma_sigma_limit=r.ewma_sigma_limit,
            window_size=r.window_size,
            min_samples=r.min_samples,
            cooldown_seconds=r.cooldown_seconds,
            created_at=r.created_at,
            updated_at=r.updated_at,
        )
        for r in rows
    ]


@router.put("/detection/rules/{rule_id}", response_model=DetectionRuleResponse)
async def update_detection_rule(
    rule_id: str,
    payload: DetectionRuleUpdate,
    current_user: User = Depends(require_roles("admin", "sre")),
    db: AsyncSession = Depends(get_db),
) -> DetectionRuleResponse:
    """Update parameters or thresholds of an existing detection rule."""
    rule = (
        await db.execute(select(DetectionRule).where(DetectionRule.id == rule_id))
    ).scalar_one_or_none()
    if rule is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Detection rule '{rule_id}' not found",
        )

    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(rule, field, value)

    if (
        rule.warning_threshold is not None
        and rule.critical_threshold is not None
        and rule.warning_threshold > rule.critical_threshold
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="warning_threshold cannot exceed critical_threshold",
        )

    db.add(
        AuditLog(
            actor_id=current_user.id,
            action="detection_rule.updated",
            resource_type="detection_rule",
            resource_id=rule.id,
            details=updates,
        )
    )
    await db.flush()
    await db.refresh(rule)
    return DetectionRuleResponse(
        id=rule.id,
        name=rule.name,
        service_name=rule.service_name,
        metric_name=rule.metric_name,
        detector_type=rule.detector_type,
        enabled=rule.enabled,
        warning_threshold=rule.warning_threshold,
        critical_threshold=rule.critical_threshold,
        z_score_threshold=rule.z_score_threshold,
        mad_threshold=rule.mad_threshold,
        ewma_alpha=rule.ewma_alpha,
        ewma_sigma_limit=rule.ewma_sigma_limit,
        window_size=rule.window_size,
        min_samples=rule.min_samples,
        cooldown_seconds=rule.cooldown_seconds,
        created_at=rule.created_at,
        updated_at=rule.updated_at,
    )
