"""Default persistent detection rules for core telemetry signals."""

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.detection.models import DetectionRule

DEFAULT_RULES: list[dict[str, object]] = [
    {
        "name": "latency-static-threshold",
        "service_name": "*",
        "metric_name": "http_request_duration_ms",
        "detector_type": "static_threshold",
        "warning_threshold": 250.0,
        "critical_threshold": 600.0,
        "cooldown_seconds": 60,
    },
    {
        "name": "latency-rolling-zscore",
        "service_name": "*",
        "metric_name": "http_request_duration_ms",
        "detector_type": "rolling_zscore",
        "z_score_threshold": 3.0,
        "window_size": 30,
        "min_samples": 10,
        "cooldown_seconds": 60,
    },
    {
        "name": "error-rate-static-threshold",
        "service_name": "*",
        "metric_name": "error_rate",
        "detector_type": "static_threshold",
        "warning_threshold": 0.05,
        "critical_threshold": 0.20,
        "cooldown_seconds": 60,
    },
    {
        "name": "memory-static-threshold",
        "service_name": "*",
        "metric_name": "memory_usage_bytes",
        "detector_type": "static_threshold",
        "warning_threshold": 400_000_000.0,
        "critical_threshold": 650_000_000.0,
        "cooldown_seconds": 60,
    },
    {
        "name": "db-connections-static-threshold",
        "service_name": "*",
        "metric_name": "database_connection_count",
        "detector_type": "static_threshold",
        "warning_threshold": 80.0,
        "critical_threshold": 95.0,
        "cooldown_seconds": 60,
    },
    {
        "name": "cpu-ewma-shift",
        "service_name": "*",
        "metric_name": "cpu_usage_percent",
        "detector_type": "ewma",
        "ewma_alpha": 0.3,
        "ewma_sigma_limit": 3.0,
        "window_size": 30,
        "min_samples": 10,
        "cooldown_seconds": 60,
    },
    {
        "name": "cpu-static-threshold",
        "service_name": "*",
        "metric_name": "cpu_usage_percent",
        "detector_type": "static_threshold",
        "warning_threshold": 75.0,
        "critical_threshold": 90.0,
        "cooldown_seconds": 60,
    },
    {
        "name": "traffic-surge-static-threshold",
        "service_name": "*",
        "metric_name": "http_requests_total",
        "detector_type": "static_threshold",
        "warning_threshold": 180.0,
        "critical_threshold": 300.0,
        "cooldown_seconds": 60,
    },
    {
        "name": "latency-mad-robust",
        "service_name": "*",
        "metric_name": "http_request_duration_ms",
        "detector_type": "mad",
        "mad_threshold": 3.5,
        "window_size": 30,
        "min_samples": 10,
        "cooldown_seconds": 60,
    },
]


async def ensure_default_detection_rules(db: AsyncSession) -> list[DetectionRule]:
    """Idempotently seed default detection rules, safe under concurrent worker startup."""
    existing_names = set(
        (await db.execute(select(DetectionRule.name))).scalars().all()
    )
    for spec in DEFAULT_RULES:
        if spec["name"] not in existing_names:
            try:
                async with db.begin_nested():
                    db.add(DetectionRule(**spec))
                    await db.flush()
            except IntegrityError:
                pass
    return list((await db.execute(select(DetectionRule))).scalars().all())
