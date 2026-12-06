"""SQLAlchemy ORM models for anomaly detection rules, executions, and anomalies."""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class DetectionRule(Base, TimestampMixin):
    """Persistent configuration for a metric/signal anomaly detector."""

    __tablename__ = "detection_rules"
    __table_args__ = (
        UniqueConstraint("service_name", "metric_name", "detector_type", name="uq_rule_sig"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    service_name: Mapped[str] = mapped_column(String(120), default="*", nullable=False, index=True)
    metric_name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    detector_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Configurable thresholds & statistical parameters
    warning_threshold: Mapped[float | None] = mapped_column(Float, nullable=True)
    critical_threshold: Mapped[float | None] = mapped_column(Float, nullable=True)
    z_score_threshold: Mapped[float] = mapped_column(Float, default=3.0, nullable=False)
    mad_threshold: Mapped[float] = mapped_column(Float, default=3.5, nullable=False)
    ewma_alpha: Mapped[float] = mapped_column(Float, default=0.3, nullable=False)
    ewma_sigma_limit: Mapped[float] = mapped_column(Float, default=3.0, nullable=False)
    window_size: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    min_samples: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    cooldown_seconds: Mapped[int] = mapped_column(Integer, default=60, nullable=False)


class DetectionExecution(Base):
    """Audit record of a detection engine run."""

    __tablename__ = "detection_executions"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    trigger: Mapped[str] = mapped_column(String(32), default="manual", nullable=False)
    include_simulated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    services_scanned: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    rules_evaluated: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    anomalies_created: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    incidents_affected: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    errors_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duration_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False, index=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Anomaly(Base):
    """Detected statistical or threshold anomaly on a service metric."""

    __tablename__ = "anomalies"
    __table_args__ = (
        Index("ix_anomalies_service_metric_ts", "service_id", "metric_name", "detected_at"),
        Index("ix_anomalies_dedup", "dedup_key", "detected_at"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    service_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("services.id", ondelete="CASCADE"), nullable=False, index=True
    )
    service_name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    metric_name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    detector_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    observed_value: Mapped[float] = mapped_column(Float, nullable=False)
    expected_value: Mapped[float] = mapped_column(Float, nullable=False)
    deviation_magnitude: Mapped[float] = mapped_column(Float, nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    confidence_rationale: Mapped[str] = mapped_column(Text, default="", nullable=False)
    dedup_key: Mapped[str] = mapped_column(String(200), nullable=False)
    detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False, index=True
    )
    evidence_refs: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    detection_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
        nullable=False,
    )
