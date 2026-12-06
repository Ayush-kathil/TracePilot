"""Detection orchestration engine connecting bounded telemetry to incidents."""

import time
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.detection.defaults import ensure_default_detection_rules
from app.detection.detectors import DETECTOR_REGISTRY, DetectorConfig, MetricSample
from app.detection.models import Anomaly, DetectionExecution, DetectionRule
from app.incidents.correlator import correlate_anomaly_to_incident
from app.telemetry.models import MetricPoint

logger = get_logger(__name__)


async def run_detection_cycle(
    db: AsyncSession,
    *,
    trigger: str = "manual",
    service_name: str | None = None,
    include_simulated: bool = True,
    lookback_minutes: int = 60,
) -> DetectionExecution:
    """Evaluate enabled detection rules over bounded recent metric windows."""
    started = datetime.now(UTC)
    t0 = time.perf_counter()

    await ensure_default_detection_rules(db)
    rules = list(
        (
            await db.execute(
                select(DetectionRule).where(DetectionRule.enabled.is_(True))
            )
        ).scalars().all()
    )

    cutoff = started - timedelta(minutes=lookback_minutes)
    svc_stmt = select(MetricPoint.service_id, MetricPoint.service_name).distinct().where(
        MetricPoint.timestamp >= cutoff
    )
    if service_name:
        svc_stmt = svc_stmt.where(MetricPoint.service_name == service_name)
    if not include_simulated:
        svc_stmt = svc_stmt.where(MetricPoint.is_simulated.is_(False))

    services = list((await db.execute(svc_stmt)).all())

    anomalies_created = 0
    incidents_affected_ids: set[str] = set()
    rules_evaluated = 0
    errors_count = 0

    for svc_id, svc_name in services:
        for rule in rules:
            if rule.service_name not in {"*", svc_name}:
                continue
            detector = DETECTOR_REGISTRY.get(rule.detector_type)
            if detector is None:
                continue

            rules_evaluated += 1
            try:
                # Evaluate real vs simulated streams separately to avoid mixing baselines
                sim_flags = [False, True] if include_simulated else [False]
                for sim_flag in sim_flags:
                    pts = list(
                        (
                            await db.execute(
                                select(MetricPoint)
                                .where(
                                    MetricPoint.service_id == svc_id,
                                    MetricPoint.metric_name == rule.metric_name,
                                    MetricPoint.is_simulated == sim_flag,
                                    MetricPoint.timestamp >= cutoff,
                                )
                                .order_by(MetricPoint.timestamp.desc())
                                .limit(rule.window_size + 10)
                            )
                        ).scalars().all()
                    )
                    if not pts:
                        continue
                    pts.reverse()
                    samples = [
                        MetricSample(id=p.id, timestamp=p.timestamp, value=p.value)
                        for p in pts
                    ]
                    cfg = DetectorConfig(
                        detector_type=rule.detector_type,
                        metric_name=rule.metric_name,
                        warning_threshold=rule.warning_threshold,
                        critical_threshold=rule.critical_threshold,
                        z_score_threshold=rule.z_score_threshold,
                        mad_threshold=rule.mad_threshold,
                        ewma_alpha=rule.ewma_alpha,
                        ewma_sigma_limit=rule.ewma_sigma_limit,
                        window_size=rule.window_size,
                        min_samples=rule.min_samples,
                    )
                    signal = detector.evaluate(samples, cfg)
                    if signal is None:
                        continue

                    dedup_key = f"{svc_name}:{rule.metric_name}:{rule.detector_type}:{sim_flag}"
                    if rule.cooldown_seconds > 0:
                        cool_cutoff = started - timedelta(seconds=rule.cooldown_seconds)
                        recent = (
                            await db.execute(
                                select(Anomaly.id)
                                .where(
                                    Anomaly.dedup_key == dedup_key,
                                    Anomaly.detected_at >= cool_cutoff,
                                )
                                .limit(1)
                            )
                        ).scalar_one_or_none()
                        if recent is not None:
                            continue

                    anomaly = Anomaly(
                        service_id=svc_id,
                        service_name=svc_name,
                        metric_name=rule.metric_name,
                        detector_type=rule.detector_type,
                        observed_value=signal.observed_value,
                        expected_value=signal.expected_value,
                        deviation_magnitude=signal.deviation_magnitude,
                        severity=signal.severity,
                        confidence=signal.confidence,
                        confidence_rationale=signal.confidence_rationale,
                        dedup_key=dedup_key,
                        detected_at=signal.detected_at,
                        evidence_refs=[
                            {"type": "metric", "id": sid} for sid in signal.evidence_sample_ids
                        ],
                        detection_metadata={**signal.metadata, "rule_id": rule.id},
                        is_simulated=sim_flag,
                    )
                    db.add(anomaly)
                    await db.flush()
                    anomalies_created += 1

                    incident, _created = await correlate_anomaly_to_incident(db, anomaly)
                    incidents_affected_ids.add(incident.id)
            except Exception:
                errors_count += 1
                logger.exception(
                    "detector_evaluation_failed",
                    rule=rule.name,
                    service=svc_name,
                )

    execution = DetectionExecution(
        trigger=trigger,
        include_simulated=include_simulated,
        services_scanned=len(services),
        rules_evaluated=rules_evaluated,
        anomalies_created=anomalies_created,
        incidents_affected=len(incidents_affected_ids),
        errors_count=errors_count,
        duration_ms=round((time.perf_counter() - t0) * 1000.0, 3),
        started_at=started,
        completed_at=datetime.now(UTC),
    )
    db.add(execution)
    await db.flush()
    return execution
