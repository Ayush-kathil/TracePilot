"""Authenticated OTLP/HTTP endpoints (/v1/traces, /v1/metrics, /v1/logs)."""

import time
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from google.protobuf.json_format import MessageToJson
from opentelemetry.proto.collector.logs.v1.logs_service_pb2 import (
    ExportLogsPartialSuccess,
    ExportLogsServiceResponse,
)
from opentelemetry.proto.collector.metrics.v1.metrics_service_pb2 import (
    ExportMetricsPartialSuccess,
    ExportMetricsServiceResponse,
)
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import (
    ExportTracePartialSuccess,
    ExportTraceServiceResponse,
)
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.session import get_db
from app.otlp.auth import IngestPrincipal, authenticate_otlp_request
from app.otlp.decoder import (
    OtlpDecodeError,
    OtlpPayloadTooLargeError,
    decode_otlp_logs,
    decode_otlp_metrics,
    decode_otlp_traces,
    decompress_if_gzip,
)
from app.otlp.limiter import RateLimitBackendUnavailableError, otlp_limiter
from app.otlp.metrics import (
    OTLP_DB_ERRORS_TOTAL,
    OTLP_EVENTS_TOTAL,
    OTLP_INGESTION_DURATION_SECONDS,
    OTLP_REQUESTS_TOTAL,
)
from app.telemetry.exceptions import BatchLimitExceededError
from app.telemetry.ingestion import ingest_logs, ingest_metrics, ingest_traces
from app.tenants.models import IngestionRecord, IntegrationCredential, IntegrationSecurityEvent

router = APIRouter(prefix="/v1", tags=["otlp"])


def _build_otlp_response(
    protocol: str,
    signal_type: str,
    *,
    rejected: int = 0,
    error_message: str = "",
) -> Response:
    """Build official OTLP/HTTP response with partial_success semantics."""
    if signal_type == "traces":
        resp: Any = (
            ExportTraceServiceResponse(
                partial_success=ExportTracePartialSuccess(
                    rejected_spans=rejected, error_message=error_message[:500]
                )
            )
            if rejected > 0
            else ExportTraceServiceResponse()
        )
    elif signal_type == "metrics":
        resp = (
            ExportMetricsServiceResponse(
                partial_success=ExportMetricsPartialSuccess(
                    rejected_data_points=rejected, error_message=error_message[:500]
                )
            )
            if rejected > 0
            else ExportMetricsServiceResponse()
        )
    else:
        resp = (
            ExportLogsServiceResponse(
                partial_success=ExportLogsPartialSuccess(
                    rejected_log_records=rejected, error_message=error_message[:500]
                )
            )
            if rejected > 0
            else ExportLogsServiceResponse()
        )

    if protocol == "otlp_http_protobuf":
        return Response(
            content=resp.SerializeToString(),
            media_type="application/x-protobuf",
            status_code=status.HTTP_200_OK,
        )
    return Response(
        content=MessageToJson(resp) if rejected > 0 else "{}",
        media_type="application/json",
        status_code=status.HTTP_200_OK,
    )


async def _handle_otlp_signal(
    request: Request,
    principal: IngestPrincipal,
    db: AsyncSession,
    *,
    signal_type: str,
    decoder: Any,
    ingestor: Any,
) -> Response:
    settings = get_settings()
    t0 = time.perf_counter()
    raw_body = await request.body()
    content_type = request.headers.get("content-type", "application/x-protobuf")
    content_encoding = request.headers.get("content-encoding", "")
    protocol = "otlp_http_json" if "json" in content_type.lower() else "otlp_http_protobuf"

    try:
        body = decompress_if_gzip(raw_body, content_encoding, settings.max_payload_bytes)
        records, protocol = decoder(
            body, content_type, default_environment=principal.project_environment
        )
    except OtlpPayloadTooLargeError as exc:
        db.add(
            IntegrationSecurityEvent(
                organization_id=principal.organization_id,
                project_id=principal.project_id,
                credential_id=principal.credential_id,
                event_type="payload_limit_exceeded",
                severity="warning",
                detail=str(exc),
                client_ip=principal.client_ip,
            )
        )
        db.add(
            IngestionRecord(
                organization_id=principal.organization_id,
                project_id=principal.project_id,
                credential_id=principal.credential_id,
                signal_type=signal_type,
                protocol=protocol,
                payload_bytes=len(raw_body),
                status="rejected",
                error_message=str(exc),
                client_ip=principal.client_ip,
            )
        )
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE, detail=str(exc)
        ) from exc
    except OtlpDecodeError as exc:
        db.add(
            IngestionRecord(
                organization_id=principal.organization_id,
                project_id=principal.project_id,
                credential_id=principal.credential_id,
                signal_type=signal_type,
                protocol=protocol,
                payload_bytes=len(raw_body),
                status="error",
                error_message=str(exc),
                client_ip=principal.client_ip,
            )
        )
        await db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if not records:
        db.add(
            IngestionRecord(
                organization_id=principal.organization_id,
                project_id=principal.project_id,
                credential_id=principal.credential_id,
                signal_type=signal_type,
                protocol=protocol,
                payload_bytes=len(raw_body),
                status="success",
                client_ip=principal.client_ip,
            )
        )
        await db.commit()
        return _build_otlp_response(protocol, signal_type)

    # Atomically reserve daily quota before ingesting batch
    try:
        reserved = await otlp_limiter.check_and_reserve_quota(
            principal.organization_id,
            len(records),
            principal.daily_quota_events,
            baseline_used=principal.daily_used_baseline,
        )
    except RateLimitBackendUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc

    if not reserved:
        db.add(
            IntegrationSecurityEvent(
                organization_id=principal.organization_id,
                project_id=principal.project_id,
                credential_id=principal.credential_id,
                event_type="daily_quota_exceeded",
                severity="error",
                detail=f"Daily event quota ({principal.daily_quota_events}) exceeded",
                client_ip=principal.client_ip,
            )
        )
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Organization daily ingestion quota exceeded",
        )

    try:
        result = await ingestor(
            db,
            records,
            organization_id=principal.organization_id,
            project_id=principal.project_id,
        )
    except BatchLimitExceededError as exc:
        await otlp_limiter.refund_quota(principal.organization_id, len(records))
        db.add(
            IngestionRecord(
                organization_id=principal.organization_id,
                project_id=principal.project_id,
                credential_id=principal.credential_id,
                signal_type=signal_type,
                protocol=protocol,
                payload_bytes=len(raw_body),
                status="rejected",
                error_message=str(exc),
                client_ip=principal.client_ip,
            )
        )
        await db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception:
        OTLP_DB_ERRORS_TOTAL.labels(signal=signal_type).inc()
        OTLP_REQUESTS_TOTAL.labels(signal=signal_type, protocol=protocol, status="500").inc()
        OTLP_INGESTION_DURATION_SECONDS.labels(signal=signal_type).observe(
            time.perf_counter() - t0
        )
        await otlp_limiter.refund_quota(principal.organization_id, len(records))
        raise

    if result.rejected > 0:
        await otlp_limiter.refund_quota(principal.organization_id, result.rejected)

    if result.accepted > 0:
        OTLP_EVENTS_TOTAL.labels(signal=signal_type, outcome="accepted").inc(result.accepted)
    if result.rejected > 0:
        OTLP_EVENTS_TOTAL.labels(signal=signal_type, outcome="rejected").inc(result.rejected)
    if result.redacted > 0:
        OTLP_EVENTS_TOTAL.labels(signal=signal_type, outcome="redacted").inc(result.redacted)

    error_summary = "; ".join(result.errors) if result.errors else ""
    db.add(
        IngestionRecord(
            organization_id=principal.organization_id,
            project_id=principal.project_id,
            credential_id=principal.credential_id,
            signal_type=signal_type,
            protocol=protocol,
            accepted_count=result.accepted,
            rejected_count=result.rejected,
            redacted_count=result.redacted,
            payload_bytes=len(raw_body),
            status=result.status,
            error_message=error_summary or None,
            client_ip=principal.client_ip,
        )
    )
    if result.accepted > 0:
        await db.execute(
            update(IntegrationCredential)
            .where(IntegrationCredential.id == principal.credential_id)
            .values(
                last_used_at=datetime.now(UTC),
                ingested_events_count=IntegrationCredential.ingested_events_count + result.accepted,
            )
        )
    await db.commit()

    OTLP_INGESTION_DURATION_SECONDS.labels(signal=signal_type).observe(time.perf_counter() - t0)

    if result.accepted == 0 and result.rejected > 0:
        OTLP_REQUESTS_TOTAL.labels(signal=signal_type, protocol=protocol, status="400").inc()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"All {result.rejected} records rejected: {error_summary}",
        )

    OTLP_REQUESTS_TOTAL.labels(signal=signal_type, protocol=protocol, status="200").inc()
    return _build_otlp_response(
        protocol, signal_type, rejected=result.rejected, error_message=error_summary
    )


@router.post("/traces")
async def otlp_ingest_traces(
    request: Request,
    principal: IngestPrincipal = Depends(authenticate_otlp_request),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Ingest OTLP traces (protobuf or JSON) authenticated by project ingestion token."""
    return await _handle_otlp_signal(
        request,
        principal,
        db,
        signal_type="traces",
        decoder=decode_otlp_traces,
        ingestor=ingest_traces,
    )


@router.post("/metrics")
async def otlp_ingest_metrics(
    request: Request,
    principal: IngestPrincipal = Depends(authenticate_otlp_request),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Ingest OTLP metrics (protobuf or JSON) authenticated by project ingestion token."""
    return await _handle_otlp_signal(
        request,
        principal,
        db,
        signal_type="metrics",
        decoder=decode_otlp_metrics,
        ingestor=ingest_metrics,
    )


@router.post("/logs")
async def otlp_ingest_logs(
    request: Request,
    principal: IngestPrincipal = Depends(authenticate_otlp_request),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Ingest OTLP logs (protobuf or JSON) authenticated by project ingestion token."""
    return await _handle_otlp_signal(
        request,
        principal,
        db,
        signal_type="logs",
        decoder=decode_otlp_logs,
        ingestor=ingest_logs,
    )
