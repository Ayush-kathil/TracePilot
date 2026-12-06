"""Bounded, indexed telemetry query services."""

from collections import defaultdict
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.common import PaginatedResponse
from app.telemetry.exceptions import InvalidTimeRangeError
from app.telemetry.models import MetricPoint, TelemetryEvent, TraceSpan
from app.telemetry.normalizer import normalize_utc
from app.telemetry.schemas import (
    LogRecordResponse,
    MetricPointResponse,
    TraceDetailResponse,
    TraceSpanResponse,
    TraceSummaryResponse,
)


def _validate_time_range(
    start_time: datetime | None, end_time: datetime | None
) -> tuple[datetime | None, datetime | None]:
    start_utc = normalize_utc(start_time) if start_time is not None else None
    end_utc = normalize_utc(end_time) if end_time is not None else None
    if start_utc is not None and end_utc is not None and start_utc > end_utc:
        raise InvalidTimeRangeError("start_time cannot be later than end_time")
    return start_utc, end_utc


async def query_logs(
    db: AsyncSession,
    *,
    project_id: str | None = None,
    service_name: str | None = None,
    level: str | None = None,
    trace_id: str | None = None,
    search: str | None = None,
    is_simulated: bool | None = None,
    start_time: datetime | None = None,
    end_time: datetime | None = None,
    limit: int = 50,
    offset: int = 0,
) -> PaginatedResponse[LogRecordResponse]:
    """Query persisted logs with indexed filters and bounded pagination."""
    start_utc, end_utc = _validate_time_range(start_time, end_time)

    stmt = select(TelemetryEvent)
    count_stmt = select(func.count()).select_from(TelemetryEvent)

    filters = []
    if project_id:
        filters.append(TelemetryEvent.project_id == project_id)
    if service_name:
        filters.append(TelemetryEvent.service_name == service_name)
    if level:
        filters.append(TelemetryEvent.level == level.upper())
    if trace_id:
        filters.append(TelemetryEvent.trace_id == trace_id)
    if is_simulated is not None:
        filters.append(TelemetryEvent.is_simulated == is_simulated)
    if start_utc is not None:
        filters.append(TelemetryEvent.timestamp >= start_utc)
    if end_utc is not None:
        filters.append(TelemetryEvent.timestamp <= end_utc)
    if search:
        filters.append(TelemetryEvent.message.ilike(f"%{search}%"))

    if filters:
        stmt = stmt.where(*filters)
        count_stmt = count_stmt.where(*filters)

    total = int((await db.execute(count_stmt)).scalar_one())
    rows = (
        await db.execute(
            stmt.order_by(TelemetryEvent.timestamp.desc()).limit(limit).offset(offset)
        )
    ).scalars().all()

    items = [
        LogRecordResponse(
            id=row.id,
            service_id=row.service_id,
            service_name=row.service_name,
            environment=row.environment,
            timestamp=row.timestamp,
            level=row.level,
            message=row.message,
            source=row.source,
            trace_id=row.trace_id,
            span_id=row.span_id,
            attributes=row.attributes,
            is_simulated=row.is_simulated,
        )
        for row in rows
    ]
    return PaginatedResponse[LogRecordResponse](
        items=items, total=total, limit=limit, offset=offset
    )


async def query_metrics(
    db: AsyncSession,
    *,
    project_id: str | None = None,
    service_name: str | None = None,
    metric_name: str | None = None,
    is_simulated: bool | None = None,
    start_time: datetime | None = None,
    end_time: datetime | None = None,
    limit: int = 100,
    offset: int = 0,
) -> PaginatedResponse[MetricPointResponse]:
    """Query persisted metric points with indexed filters and bounded pagination."""
    start_utc, end_utc = _validate_time_range(start_time, end_time)

    stmt = select(MetricPoint)
    count_stmt = select(func.count()).select_from(MetricPoint)

    filters = []
    if project_id:
        filters.append(MetricPoint.project_id == project_id)
    if service_name:
        filters.append(MetricPoint.service_name == service_name)
    if metric_name:
        filters.append(MetricPoint.metric_name == metric_name)
    if is_simulated is not None:
        filters.append(MetricPoint.is_simulated == is_simulated)
    if start_utc is not None:
        filters.append(MetricPoint.timestamp >= start_utc)
    if end_utc is not None:
        filters.append(MetricPoint.timestamp <= end_utc)

    if filters:
        stmt = stmt.where(*filters)
        count_stmt = count_stmt.where(*filters)

    total = int((await db.execute(count_stmt)).scalar_one())
    rows = (
        await db.execute(
            stmt.order_by(MetricPoint.timestamp.desc()).limit(limit).offset(offset)
        )
    ).scalars().all()

    items = [
        MetricPointResponse(
            id=row.id,
            service_id=row.service_id,
            service_name=row.service_name,
            environment=row.environment,
            metric_name=row.metric_name,
            metric_type=row.metric_type,
            unit=row.unit,
            value=row.value,
            labels=row.labels,
            timestamp=row.timestamp,
            is_simulated=row.is_simulated,
        )
        for row in rows
    ]
    return PaginatedResponse[MetricPointResponse](
        items=items, total=total, limit=limit, offset=offset
    )


async def query_traces(
    db: AsyncSession,
    *,
    project_id: str | None = None,
    service_name: str | None = None,
    status_filter: str | None = None,
    is_simulated: bool | None = None,
    start_time: datetime | None = None,
    end_time: datetime | None = None,
    limit: int = 30,
    offset: int = 0,
) -> PaginatedResponse[TraceSummaryResponse]:
    """Query recent distributed trace summaries with bounded span fetch."""
    start_utc, end_utc = _validate_time_range(start_time, end_time)

    trace_id_stmt = select(TraceSpan.trace_id).distinct()
    filters = []
    if project_id:
        filters.append(TraceSpan.project_id == project_id)
    if service_name:
        filters.append(TraceSpan.service_name == service_name)
    if status_filter:
        filters.append(TraceSpan.status == status_filter.upper())
    if is_simulated is not None:
        filters.append(TraceSpan.is_simulated == is_simulated)
    if start_utc is not None:
        filters.append(TraceSpan.start_time >= start_utc)
    if end_utc is not None:
        filters.append(TraceSpan.start_time <= end_utc)

    if filters:
        trace_id_stmt = trace_id_stmt.where(*filters)

    all_trace_ids = list((await db.execute(trace_id_stmt)).scalars().all())
    total = len(all_trace_ids)
    page_ids = all_trace_ids[offset : offset + limit]
    if not page_ids:
        return PaginatedResponse[TraceSummaryResponse](
            items=[], total=total, limit=limit, offset=offset
        )

    spans = (
        await db.execute(
            select(TraceSpan)
            .where(TraceSpan.trace_id.in_(page_ids))
            .order_by(TraceSpan.start_time.asc())
        )
    ).scalars().all()

    grouped: dict[str, list[TraceSpan]] = defaultdict(list)
    for sp in spans:
        grouped[sp.trace_id].append(sp)

    summaries: list[TraceSummaryResponse] = []
    for tid, group in grouped.items():
        root = next((s for s in group if s.parent_span_id is None), group[0])
        min_start = min(s.start_time for s in group)
        max_end = max(s.end_time for s in group)
        total_dur = max(
            round((max_end - min_start).total_seconds() * 1000.0, 3),
            max(s.duration_ms for s in group),
        )
        summaries.append(
            TraceSummaryResponse(
                trace_id=tid,
                root_service=root.service_name,
                root_operation=root.operation_name,
                services=sorted({s.service_name for s in group}),
                span_count=len(group),
                error_count=sum(1 for s in group if s.status == "ERROR"),
                start_time=min_start,
                total_duration_ms=total_dur,
                is_simulated=any(s.is_simulated for s in group),
            )
        )

    summaries.sort(key=lambda s: s.start_time, reverse=True)
    return PaginatedResponse[TraceSummaryResponse](
        items=summaries, total=total, limit=limit, offset=offset
    )


async def get_trace_detail(db: AsyncSession, trace_id: str) -> TraceDetailResponse | None:
    """Return ordered spans and metadata for a single trace ID."""
    spans = (
        await db.execute(
            select(TraceSpan)
            .where(TraceSpan.trace_id == trace_id)
            .order_by(TraceSpan.start_time.asc())
        )
    ).scalars().all()

    if not spans:
        return None

    min_start = min(s.start_time for s in spans)
    max_end = max(s.end_time for s in spans)
    total_dur = max(
        round((max_end - min_start).total_seconds() * 1000.0, 3),
        max(s.duration_ms for s in spans),
    )

    return TraceDetailResponse(
        trace_id=trace_id,
        services=sorted({s.service_name for s in spans}),
        span_count=len(spans),
        error_count=sum(1 for s in spans if s.status == "ERROR"),
        start_time=min_start,
        total_duration_ms=total_dur,
        is_simulated=any(s.is_simulated for s in spans),
        spans=[
            TraceSpanResponse(
                id=s.id,
                trace_id=s.trace_id,
                span_id=s.span_id,
                parent_span_id=s.parent_span_id,
                service_id=s.service_id,
                service_name=s.service_name,
                environment=s.environment,
                operation_name=s.operation_name,
                start_time=s.start_time,
                end_time=s.end_time,
                duration_ms=s.duration_ms,
                status=s.status,
                attributes=s.attributes,
                is_simulated=s.is_simulated,
            )
            for s in spans
        ],
    )
