"""Telemetry ingestion, query, and retention API endpoints."""

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_roles
from app.core.config import get_settings
from app.db.session import get_db
from app.models.audit import AuditLog
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.telemetry.exceptions import BatchLimitExceededError, InvalidTimeRangeError
from app.telemetry.ingestion import ingest_logs, ingest_metrics, ingest_traces
from app.telemetry.query import get_trace_detail, query_logs, query_metrics, query_traces
from app.telemetry.retention import purge_expired_telemetry
from app.telemetry.schemas import (
    IngestResponse,
    LogRecordResponse,
    MetricPointResponse,
    RetentionPurgeResponse,
    TraceDetailResponse,
    TraceSummaryResponse,
)
from app.tenants.service import require_project_membership

router = APIRouter(prefix="/telemetry", tags=["telemetry"])


class RawBatchPayload(BaseModel):
    """Envelope accepting a list of raw telemetry records for item-level validation."""

    records: list[dict[str, Any]] = Field(min_length=1)


async def _enforce_payload_size(request: Request) -> None:
    """Reject requests whose body exceeds MAX_PAYLOAD_BYTES."""
    max_bytes = get_settings().max_payload_bytes
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            if int(content_length) > max_bytes:
                raise HTTPException(
                    status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    detail=f"Payload exceeds maximum allowed size of {max_bytes} bytes",
                )
        except ValueError:
            pass
    body = await request.body()
    if len(body) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"Payload exceeds maximum allowed size of {max_bytes} bytes",
        )


@router.post("/logs", response_model=IngestResponse)
async def ingest_logs_endpoint(
    payload: RawBatchPayload,
    _size_guard: None = Depends(_enforce_payload_size),
    _current_user: User = Depends(require_roles("admin", "sre", "engineer")),
    db: AsyncSession = Depends(get_db),
) -> IngestResponse:
    """Ingest a batch of application logs with validation, normalization, and redaction."""
    try:
        return await ingest_logs(db, payload.records)
    except BatchLimitExceededError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/metrics", response_model=IngestResponse)
async def ingest_metrics_endpoint(
    payload: RawBatchPayload,
    _size_guard: None = Depends(_enforce_payload_size),
    _current_user: User = Depends(require_roles("admin", "sre", "engineer")),
    db: AsyncSession = Depends(get_db),
) -> IngestResponse:
    """Ingest a batch of counter, gauge, or histogram metric observations."""
    try:
        return await ingest_metrics(db, payload.records)
    except BatchLimitExceededError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/traces", response_model=IngestResponse)
async def ingest_traces_endpoint(
    payload: RawBatchPayload,
    _size_guard: None = Depends(_enforce_payload_size),
    _current_user: User = Depends(require_roles("admin", "sre", "engineer")),
    db: AsyncSession = Depends(get_db),
) -> IngestResponse:
    """Ingest a batch of distributed trace spans."""
    try:
        return await ingest_traces(db, payload.records)
    except BatchLimitExceededError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/logs", response_model=PaginatedResponse[LogRecordResponse])
async def list_logs_endpoint(
    project_id: str | None = Query(default=None),
    service_name: str | None = Query(default=None),
    level: str | None = Query(default=None),
    trace_id: str | None = Query(default=None),
    search: str | None = Query(default=None, max_length=200),
    is_simulated: bool | None = Query(default=None),
    start_time: datetime | None = Query(default=None),
    end_time: datetime | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[LogRecordResponse]:
    """Query ingested logs with indexed filters and pagination."""
    if project_id:
        await require_project_membership(db, current_user, project_id)
    try:
        return await query_logs(
            db,
            project_id=project_id,
            service_name=service_name,
            level=level,
            trace_id=trace_id,
            search=search,
            is_simulated=is_simulated,
            start_time=start_time,
            end_time=end_time,
            limit=limit,
            offset=offset,
        )
    except InvalidTimeRangeError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/metrics", response_model=PaginatedResponse[MetricPointResponse])
async def list_metrics_endpoint(
    project_id: str | None = Query(default=None),
    service_name: str | None = Query(default=None),
    metric_name: str | None = Query(default=None),
    is_simulated: bool | None = Query(default=None),
    start_time: datetime | None = Query(default=None),
    end_time: datetime | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[MetricPointResponse]:
    """Query ingested metric observations with indexed filters and pagination."""
    if project_id:
        await require_project_membership(db, current_user, project_id)
    try:
        return await query_metrics(
            db,
            project_id=project_id,
            service_name=service_name,
            metric_name=metric_name,
            is_simulated=is_simulated,
            start_time=start_time,
            end_time=end_time,
            limit=limit,
            offset=offset,
        )
    except InvalidTimeRangeError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/traces", response_model=PaginatedResponse[TraceSummaryResponse])
async def list_traces_endpoint(
    project_id: str | None = Query(default=None),
    service_name: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    is_simulated: bool | None = Query(default=None),
    start_time: datetime | None = Query(default=None),
    end_time: datetime | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[TraceSummaryResponse]:
    """Query distributed trace summaries with pagination."""
    if project_id:
        await require_project_membership(db, current_user, project_id)
    try:
        return await query_traces(
            db,
            project_id=project_id,
            service_name=service_name,
            status_filter=status_filter,
            is_simulated=is_simulated,
            start_time=start_time,
            end_time=end_time,
            limit=limit,
            offset=offset,
        )
    except InvalidTimeRangeError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/traces/{trace_id}", response_model=TraceDetailResponse)
async def get_trace_endpoint(
    trace_id: str,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TraceDetailResponse:
    """Retrieve all spans for a specific distributed trace."""
    detail = await get_trace_detail(db, trace_id)
    if detail is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Trace '{trace_id}' not found",
        )
    return detail


@router.post("/retention/purge", response_model=RetentionPurgeResponse)
async def purge_retention_endpoint(
    retention_hours: int | None = Query(default=None, ge=1, le=8760),
    current_user: User = Depends(require_roles("admin", "sre")),
    db: AsyncSession = Depends(get_db),
) -> RetentionPurgeResponse:
    """Purge telemetry older than the configured or specified retention window."""
    result = await purge_expired_telemetry(db, retention_hours=retention_hours)
    db.add(
        AuditLog(
            actor_id=current_user.id,
            action="telemetry.retention_purged",
            resource_type="telemetry",
            details=result.model_dump(),
        )
    )
    return result
