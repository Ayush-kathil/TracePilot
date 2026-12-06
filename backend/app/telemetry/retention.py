"""Configurable retention cleanup for bounded telemetry storage."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import CursorResult, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.telemetry.models import MetricPoint, TelemetryEvent, TraceSpan
from app.telemetry.schemas import RetentionPurgeResponse


async def purge_expired_telemetry(
    db: AsyncSession, retention_hours: int | None = None
) -> RetentionPurgeResponse:
    """Delete telemetry logs, metrics, and spans older than the retention window."""
    hours = (
        retention_hours
        if retention_hours is not None
        else get_settings().telemetry_retention_hours
    )
    cutoff = datetime.now(UTC) - timedelta(hours=hours)

    log_res = await db.execute(
        delete(TelemetryEvent).where(TelemetryEvent.timestamp < cutoff)
    )
    metric_res = await db.execute(
        delete(MetricPoint).where(MetricPoint.timestamp < cutoff)
    )
    span_res = await db.execute(
        delete(TraceSpan).where(TraceSpan.start_time < cutoff)
    )

    def _rowcount(res: object) -> int:
        if isinstance(res, CursorResult):
            return int(res.rowcount or 0)
        return 0

    return RetentionPurgeResponse(
        deleted_logs=_rowcount(log_res),
        deleted_metrics=_rowcount(metric_res),
        deleted_spans=_rowcount(span_res),
        retention_hours=hours,
    )
