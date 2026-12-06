"""Read-only, time-bounded telemetry and incident investigation tools."""

import statistics
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.detection.models import Anomaly
from app.incidents.models import Incident, IncidentAnomaly
from app.telemetry.models import MetricPoint, TelemetryEvent, TraceSpan


async def load_incident_context_tool(
    db: AsyncSession, incident_id: str
) -> dict[str, Any] | None:
    """Load incident metadata and linked anomalies (read-only)."""
    inc = (
        await db.execute(select(Incident).where(Incident.id == incident_id))
    ).scalar_one_or_none()
    if inc is None:
        return None

    anomalies = list(
        (
            await db.execute(
                select(Anomaly)
                .join(IncidentAnomaly, IncidentAnomaly.anomaly_id == Anomaly.id)
                .where(IncidentAnomaly.incident_id == inc.id)
                .order_by(Anomaly.detected_at.desc())
                .limit(20)
            )
        ).scalars().all()
    )
    return {
        "incident": inc,
        "anomalies": anomalies,
    }


async def search_logs_tool(
    db: AsyncSession,
    *,
    service_name: str,
    start_time: datetime,
    end_time: datetime,
    levels: tuple[str, ...] = ("CRITICAL", "ERROR", "WARNING"),
    limit: int = 20,
) -> list[TelemetryEvent]:
    """Query bounded error/warning logs for a service within a time window."""
    capped = max(1, min(limit, 50))
    rows = (
        await db.execute(
            select(TelemetryEvent)
            .where(
                TelemetryEvent.service_name == service_name,
                TelemetryEvent.level.in_(levels),
                TelemetryEvent.timestamp >= start_time,
                TelemetryEvent.timestamp <= end_time,
            )
            .order_by(TelemetryEvent.timestamp.desc())
            .limit(capped)
        )
    ).scalars().all()
    return list(rows)


async def analyze_metrics_tool(
    db: AsyncSession,
    *,
    service_name: str,
    metric_name: str,
    start_time: datetime,
    end_time: datetime,
    limit: int = 60,
) -> dict[str, Any]:
    """Compute bounded summary statistics (mean, stdev, min, max, pct_change) for a metric."""
    capped = max(1, min(limit, 200))
    pts = list(
        (
            await db.execute(
                select(MetricPoint)
                .where(
                    MetricPoint.service_name == service_name,
                    MetricPoint.metric_name == metric_name,
                    MetricPoint.timestamp >= start_time,
                    MetricPoint.timestamp <= end_time,
                )
                .order_by(MetricPoint.timestamp.asc())
                .limit(capped)
            )
        ).scalars().all()
    )
    if not pts:
        return {"count": 0, "points": []}

    values = [p.value for p in pts]
    mean_v = statistics.fmean(values)
    std_v = statistics.pstdev(values) if len(values) > 1 else 0.0
    first_v = values[0]
    latest_v = values[-1]
    pct_change = ((latest_v - first_v) / abs(first_v) * 100.0) if abs(first_v) > 1e-9 else 0.0
    return {
        "count": len(pts),
        "mean": round(mean_v, 4),
        "stdev": round(std_v, 4),
        "min": round(min(values), 4),
        "max": round(max(values), 4),
        "latest": round(latest_v, 4),
        "pct_change": round(pct_change, 2),
        "points": pts,
    }


async def analyze_traces_tool(
    db: AsyncSession,
    *,
    service_name: str,
    start_time: datetime,
    end_time: datetime,
    limit: int = 30,
) -> dict[str, Any]:
    """Inspect recent spans for a service, highlighting ERROR and slow spans."""
    capped = max(1, min(limit, 100))
    spans = list(
        (
            await db.execute(
                select(TraceSpan)
                .where(
                    TraceSpan.service_name == service_name,
                    TraceSpan.start_time >= start_time,
                    TraceSpan.start_time <= end_time,
                )
                .order_by(TraceSpan.start_time.desc())
                .limit(capped)
            )
        ).scalars().all()
    )
    error_spans = [s for s in spans if s.status == "ERROR"]
    slow_spans = [s for s in spans if s.duration_ms >= 200.0]
    trace_ids = sorted({s.trace_id for s in spans})
    return {
        "total_spans": len(spans),
        "error_spans": error_spans,
        "slow_spans": slow_spans,
        "trace_ids": trace_ids,
    }


async def analyze_dependencies_tool(
    db: AsyncSession,
    *,
    service_name: str,
    trace_ids: list[str],
) -> dict[str, Any]:
    """Derive upstream/downstream dependencies strictly from observed TraceSpan links."""
    if not trace_ids:
        return {"upstream": [], "downstream": [], "failing_dependencies": []}

    all_spans = list(
        (
            await db.execute(
                select(TraceSpan)
                .where(TraceSpan.trace_id.in_(trace_ids[:20]))
                .limit(200)
            )
        ).scalars().all()
    )
    by_span_id = {s.span_id: s for s in all_spans}
    upstream: set[str] = set()
    downstream: set[str] = set()
    failing_deps: set[str] = set()

    for sp in all_spans:
        if sp.parent_span_id and sp.parent_span_id in by_span_id:
            parent = by_span_id[sp.parent_span_id]
            if sp.service_name == service_name and parent.service_name != service_name:
                upstream.add(parent.service_name)
            if parent.service_name == service_name and sp.service_name != service_name:
                downstream.add(sp.service_name)
                if sp.status == "ERROR":
                    failing_deps.add(sp.service_name)

    return {
        "upstream": sorted(upstream),
        "downstream": sorted(downstream),
        "failing_dependencies": sorted(failing_deps),
    }


async def search_historical_incidents_tool(
    db: AsyncSession,
    *,
    service_name: str,
    signal_name: str,
    exclude_incident_id: str,
    limit: int = 5,
) -> list[Incident]:
    """Retrieve past resolved or closed incidents on the same service or signal."""
    capped = max(1, min(limit, 10))
    rows = (
        await db.execute(
            select(Incident)
            .where(
                Incident.id != exclude_incident_id,
                Incident.service_name == service_name,
                Incident.status.in_(("RESOLVED", "CLOSED")),
            )
            .order_by(Incident.resolved_at.desc())
            .limit(capped)
        )
    ).scalars().all()
    # Prioritize matching signal_name first
    return sorted(rows, key=lambda inc: inc.signal_name == signal_name, reverse=True)
