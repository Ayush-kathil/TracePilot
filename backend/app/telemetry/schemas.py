"""Pydantic v2 schemas for telemetry ingestion and query APIs."""

import math
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

SERVICE_NAME_PATTERN = r"^[a-zA-Z0-9][a-zA-Z0-9._-]{1,119}$"
TRACE_ID_PATTERN = r"^[a-fA-F0-9\-]{8,64}$"
SPAN_ID_PATTERN = r"^[a-fA-F0-9\-]{4,32}$"

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
MetricType = Literal["counter", "gauge", "histogram"]
SpanStatus = Literal["OK", "ERROR", "UNSET"]


class LogIngestItem(BaseModel):
    """Single application log record for ingestion."""

    timestamp: datetime | None = None
    level: LogLevel = "INFO"
    message: str = Field(min_length=1, max_length=8192)
    service_name: str = Field(pattern=SERVICE_NAME_PATTERN)
    environment: str = Field(default="production", min_length=1, max_length=50)
    trace_id: str | None = Field(default=None, pattern=TRACE_ID_PATTERN)
    span_id: str | None = Field(default=None, pattern=SPAN_ID_PATTERN)
    source: str = Field(default="app", min_length=1, max_length=120)
    attributes: dict[str, Any] = Field(default_factory=dict)
    is_simulated: bool = False

    @field_validator("attributes")
    @classmethod
    def validate_attribute_count(cls, v: dict[str, Any]) -> dict[str, Any]:
        """Prevent unbounded attribute maps."""
        if len(v) > 50:
            raise ValueError("Log attributes cannot exceed 50 keys")
        return v


class LogBatchIngestRequest(BaseModel):
    """Batch log ingestion payload."""

    records: list[LogIngestItem] = Field(min_length=1)


class MetricIngestItem(BaseModel):
    """Single metric observation for ingestion."""

    metric_name: str = Field(min_length=1, max_length=120, pattern=r"^[a-zA-Z0-9_.:-]+$")
    service_name: str = Field(pattern=SERVICE_NAME_PATTERN)
    timestamp: datetime | None = None
    value: float
    metric_type: MetricType = "gauge"
    unit: str = Field(default="1", min_length=1, max_length=32)
    labels: dict[str, str] = Field(default_factory=dict)
    environment: str = Field(default="production", min_length=1, max_length=50)
    is_simulated: bool = False

    @field_validator("value")
    @classmethod
    def validate_finite_value(cls, v: float) -> float:
        """Reject NaN or Inf metric values."""
        if not math.isfinite(v):
            raise ValueError("Metric value must be finite")
        return v

    @field_validator("labels")
    @classmethod
    def validate_labels(cls, v: dict[str, str]) -> dict[str, str]:
        """Enforce bounded label cardinality per metric point."""
        if len(v) > 15:
            raise ValueError("Metric labels cannot exceed 15 key-value pairs")
        for key, val in v.items():
            if len(key) > 64 or len(val) > 128:
                raise ValueError("Metric label key/value exceeds maximum length")
        return v


class MetricBatchIngestRequest(BaseModel):
    """Batch metric ingestion payload."""

    records: list[MetricIngestItem] = Field(min_length=1)


class TraceSpanIngestItem(BaseModel):
    """Single distributed trace span for ingestion."""

    trace_id: str = Field(pattern=TRACE_ID_PATTERN)
    span_id: str = Field(pattern=SPAN_ID_PATTERN)
    parent_span_id: str | None = Field(default=None, pattern=SPAN_ID_PATTERN)
    service_name: str = Field(pattern=SERVICE_NAME_PATTERN)
    operation_name: str = Field(min_length=1, max_length=200)
    start_time: datetime
    end_time: datetime | None = None
    duration_ms: float | None = Field(default=None, ge=0.0)
    status: SpanStatus = "OK"
    attributes: dict[str, Any] = Field(default_factory=dict)
    environment: str = Field(default="production", min_length=1, max_length=50)
    is_simulated: bool = False

    @field_validator("attributes")
    @classmethod
    def validate_attribute_count(cls, v: dict[str, Any]) -> dict[str, Any]:
        """Prevent unbounded span attribute maps."""
        if len(v) > 50:
            raise ValueError("Span attributes cannot exceed 50 keys")
        return v

    @model_validator(mode="after")
    def validate_timing(self) -> "TraceSpanIngestItem":
        """Ensure either end_time or duration_ms is valid and non-negative."""
        if self.end_time is None and self.duration_ms is None:
            raise ValueError("Either end_time or duration_ms must be provided")
        if self.parent_span_id is not None and self.parent_span_id == self.span_id:
            raise ValueError("parent_span_id cannot equal span_id")
        return self


class TraceBatchIngestRequest(BaseModel):
    """Batch distributed trace span ingestion payload."""

    records: list[TraceSpanIngestItem] = Field(min_length=1)


class IngestResponse(BaseModel):
    """Structured batch ingestion statistics."""

    accepted: int
    rejected: int
    redacted: int
    status: Literal["success", "partial_success", "rejected"]
    errors: list[str] = Field(default_factory=list)


class LogRecordResponse(BaseModel):
    """Persisted log record returned by query API."""

    id: str
    service_id: str
    service_name: str
    environment: str
    timestamp: datetime
    level: str
    message: str
    source: str
    trace_id: str | None
    span_id: str | None
    attributes: dict[str, Any]
    is_simulated: bool


class MetricPointResponse(BaseModel):
    """Persisted metric observation returned by query API."""

    id: str
    service_id: str
    service_name: str
    environment: str
    metric_name: str
    metric_type: str
    unit: str
    value: float
    labels: dict[str, str]
    timestamp: datetime
    is_simulated: bool


class TraceSpanResponse(BaseModel):
    """Persisted trace span returned by query API."""

    id: str
    trace_id: str
    span_id: str
    parent_span_id: str | None
    service_id: str
    service_name: str
    environment: str
    operation_name: str
    start_time: datetime
    end_time: datetime
    duration_ms: float
    status: str
    attributes: dict[str, Any]
    is_simulated: bool


class TraceSummaryResponse(BaseModel):
    """Aggregated trace list entry."""

    trace_id: str
    root_service: str
    root_operation: str
    services: list[str]
    span_count: int
    error_count: int
    start_time: datetime
    total_duration_ms: float
    is_simulated: bool


class TraceDetailResponse(BaseModel):
    """Complete trace view with ordered spans and service summary."""

    trace_id: str
    services: list[str]
    span_count: int
    error_count: int
    start_time: datetime
    total_duration_ms: float
    is_simulated: bool
    spans: list[TraceSpanResponse]


class RetentionPurgeResponse(BaseModel):
    """Summary of expired telemetry records removed."""

    deleted_logs: int
    deleted_metrics: int
    deleted_spans: int
    retention_hours: int
