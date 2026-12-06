"""Pydantic v2 schemas for anomaly detection rules, runs, and anomaly records."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

DetectorType = Literal["static_threshold", "rolling_zscore", "ewma", "mad"]
AnomalySeverity = Literal["INFO", "LOW", "MEDIUM", "HIGH", "CRITICAL"]


class DetectionRuleResponse(BaseModel):
    """Persisted detection rule configuration."""

    id: str
    name: str
    service_name: str
    metric_name: str
    detector_type: DetectorType
    enabled: bool
    warning_threshold: float | None
    critical_threshold: float | None
    z_score_threshold: float
    mad_threshold: float
    ewma_alpha: float
    ewma_sigma_limit: float
    window_size: int
    min_samples: int
    cooldown_seconds: int
    created_at: datetime
    updated_at: datetime


class DetectionRuleUpdate(BaseModel):
    """Validated update payload for a detection rule."""

    enabled: bool | None = None
    warning_threshold: float | None = None
    critical_threshold: float | None = None
    z_score_threshold: float | None = Field(default=None, gt=0.5, le=20.0)
    mad_threshold: float | None = Field(default=None, gt=0.5, le=20.0)
    ewma_alpha: float | None = Field(default=None, gt=0.01, le=0.99)
    ewma_sigma_limit: float | None = Field(default=None, gt=0.5, le=20.0)
    window_size: int | None = Field(default=None, ge=5, le=500)
    min_samples: int | None = Field(default=None, ge=3, le=200)
    cooldown_seconds: int | None = Field(default=None, ge=0, le=86400)


class DetectionRunRequest(BaseModel):
    """Parameters to trigger an on-demand detection cycle."""

    service_name: str | None = None
    include_simulated: bool = True
    lookback_minutes: int = Field(default=60, ge=5, le=1440)


class DetectionExecutionResponse(BaseModel):
    """Execution metadata for a detection engine run."""

    id: str
    trigger: str
    include_simulated: bool
    services_scanned: int
    rules_evaluated: int
    anomalies_created: int
    incidents_affected: int
    errors_count: int
    duration_ms: float
    started_at: datetime
    completed_at: datetime | None


class AnomalyResponse(BaseModel):
    """Persisted anomaly detection result."""

    id: str
    service_id: str
    service_name: str
    metric_name: str
    detector_type: str
    observed_value: float
    expected_value: float
    deviation_magnitude: float
    severity: str
    confidence: float | None
    confidence_rationale: str
    detected_at: datetime
    evidence_refs: list[dict[str, Any]]
    detection_metadata: dict[str, Any]
    is_simulated: bool
    incident_id: str | None = None
