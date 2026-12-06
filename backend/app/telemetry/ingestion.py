"""Batch telemetry ingestion pipeline with validation, normalization, and redaction."""

from typing import Any, Literal

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.telemetry.exceptions import BatchLimitExceededError
from app.telemetry.models import MetricPoint, TelemetryEvent, TraceSpan
from app.telemetry.normalizer import normalize_span_timing, normalize_utc
from app.telemetry.redaction import redact_mapping, redact_text
from app.telemetry.schemas import (
    IngestResponse,
    LogIngestItem,
    MetricIngestItem,
    TraceSpanIngestItem,
)
from app.telemetry.storage import SQLTelemetryStore, TelemetryStore


def _compute_status(
    accepted: int, rejected: int
) -> Literal["success", "partial_success", "rejected"]:
    if accepted > 0 and rejected == 0:
        return "success"
    if accepted > 0 and rejected > 0:
        return "partial_success"
    return "rejected"


def _enforce_batch_limit(count: int) -> None:
    max_batch = get_settings().max_ingest_batch_size
    if count > max_batch:
        raise BatchLimitExceededError(
            f"Batch size {count} exceeds maximum allowed limit of {max_batch}"
        )


async def ingest_logs(
    db: AsyncSession,
    raw_records: list[dict[str, Any]],
    store: TelemetryStore | None = None,
    *,
    organization_id: str | None = None,
    project_id: str | None = None,
) -> IngestResponse:
    """Validate, normalize, redact, and persist a batch of log records."""
    _enforce_batch_limit(len(raw_records))
    storage = store or SQLTelemetryStore(db)

    valid_items: list[LogIngestItem] = []
    errors: list[str] = []
    rejected = 0

    for idx, raw in enumerate(raw_records):
        try:
            valid_items.append(LogIngestItem.model_validate(raw))
        except ValidationError as exc:
            rejected += 1
            errors.append(f"record[{idx}]: {exc.errors()[0]['msg']}")

    if not valid_items:
        return IngestResponse(
            accepted=0, rejected=rejected, redacted=0, status="rejected", errors=errors[:10]
        )

    service_names = {item.service_name for item in valid_items}
    service_map = await storage.resolve_service_ids(
        service_names,
        environment=valid_items[0].environment,
        organization_id=organization_id,
        project_id=project_id,
    )

    events: list[TelemetryEvent] = []
    redacted_count = 0
    for item in valid_items:
        clean_msg, msg_redacted = redact_text(item.message)
        clean_attrs, attrs_redacted = redact_mapping(item.attributes)
        if msg_redacted or attrs_redacted:
            redacted_count += 1

        events.append(
            TelemetryEvent(
                organization_id=organization_id,
                project_id=project_id,
                service_id=service_map[item.service_name],
                service_name=item.service_name,
                environment=item.environment,
                timestamp=normalize_utc(item.timestamp),
                level=item.level,
                message=clean_msg,
                source=item.source,
                trace_id=item.trace_id,
                span_id=item.span_id,
                attributes=clean_attrs,
                is_simulated=item.is_simulated,
            )
        )

    await storage.save_logs(events)
    accepted = len(events)
    return IngestResponse(
        accepted=accepted,
        rejected=rejected,
        redacted=redacted_count,
        status=_compute_status(accepted, rejected),
        errors=errors[:10],
    )


async def ingest_metrics(
    db: AsyncSession,
    raw_records: list[dict[str, Any]],
    store: TelemetryStore | None = None,
    *,
    organization_id: str | None = None,
    project_id: str | None = None,
) -> IngestResponse:
    """Validate, normalize, and persist a batch of metric observations."""
    _enforce_batch_limit(len(raw_records))
    storage = store or SQLTelemetryStore(db)

    valid_items: list[MetricIngestItem] = []
    errors: list[str] = []
    rejected = 0

    for idx, raw in enumerate(raw_records):
        try:
            valid_items.append(MetricIngestItem.model_validate(raw))
        except ValidationError as exc:
            rejected += 1
            errors.append(f"record[{idx}]: {exc.errors()[0]['msg']}")

    if not valid_items:
        return IngestResponse(
            accepted=0, rejected=rejected, redacted=0, status="rejected", errors=errors[:10]
        )

    service_names = {item.service_name for item in valid_items}
    service_map = await storage.resolve_service_ids(
        service_names,
        environment=valid_items[0].environment,
        organization_id=organization_id,
        project_id=project_id,
    )

    points = [
        MetricPoint(
            organization_id=organization_id,
            project_id=project_id,
            service_id=service_map[item.service_name],
            service_name=item.service_name,
            environment=item.environment,
            metric_name=item.metric_name,
            metric_type=item.metric_type,
            unit=item.unit,
            value=item.value,
            labels=item.labels,
            timestamp=normalize_utc(item.timestamp),
            is_simulated=item.is_simulated,
        )
        for item in valid_items
    ]

    await storage.save_metrics(points)
    accepted = len(points)
    return IngestResponse(
        accepted=accepted,
        rejected=rejected,
        redacted=0,
        status=_compute_status(accepted, rejected),
        errors=errors[:10],
    )


async def ingest_traces(
    db: AsyncSession,
    raw_records: list[dict[str, Any]],
    store: TelemetryStore | None = None,
    *,
    organization_id: str | None = None,
    project_id: str | None = None,
) -> IngestResponse:
    """Validate, normalize timing, redact attributes, and persist trace spans."""
    _enforce_batch_limit(len(raw_records))
    storage = store or SQLTelemetryStore(db)

    parsed: list[tuple[TraceSpanIngestItem, Any, Any, float]] = []
    errors: list[str] = []
    rejected = 0

    for idx, raw in enumerate(raw_records):
        try:
            item = TraceSpanIngestItem.model_validate(raw)
            start_utc, end_utc, dur_ms = normalize_span_timing(
                item.start_time, item.end_time, item.duration_ms
            )
            parsed.append((item, start_utc, end_utc, dur_ms))
        except (ValidationError, ValueError) as exc:
            rejected += 1
            msg = exc.errors()[0]["msg"] if isinstance(exc, ValidationError) else str(exc)
            errors.append(f"record[{idx}]: {msg}")

    if not parsed:
        return IngestResponse(
            accepted=0, rejected=rejected, redacted=0, status="rejected", errors=errors[:10]
        )

    service_names = {item.service_name for item, _, _, _ in parsed}
    service_map = await storage.resolve_service_ids(
        service_names,
        environment=parsed[0][0].environment,
        organization_id=organization_id,
        project_id=project_id,
    )

    spans: list[TraceSpan] = []
    redacted_count = 0
    for item, start_utc, end_utc, dur_ms in parsed:
        clean_attrs, attrs_redacted = redact_mapping(item.attributes)
        if attrs_redacted:
            redacted_count += 1
        spans.append(
            TraceSpan(
                organization_id=organization_id,
                project_id=project_id,
                trace_id=item.trace_id,
                span_id=item.span_id,
                parent_span_id=item.parent_span_id,
                service_id=service_map[item.service_name],
                service_name=item.service_name,
                environment=item.environment,
                operation_name=item.operation_name,
                start_time=start_utc,
                end_time=end_utc,
                duration_ms=dur_ms,
                status=item.status,
                attributes=clean_attrs,
                is_simulated=item.is_simulated,
            )
        )

    await storage.save_spans(spans)
    accepted = len(spans)
    return IngestResponse(
        accepted=accepted,
        rejected=rejected,
        redacted=redacted_count,
        status=_compute_status(accepted, rejected),
        errors=errors[:10],
    )
