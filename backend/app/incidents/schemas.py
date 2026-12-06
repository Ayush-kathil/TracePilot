"""Pydantic v2 schemas for persistent incident lifecycle management."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.detection.schemas import AnomalyResponse

IncidentStatus = Literal["OPEN", "ACKNOWLEDGED", "INVESTIGATING", "RESOLVED", "CLOSED"]
IncidentSeverity = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]


class IncidentCreateRequest(BaseModel):
    """Manual incident creation payload."""

    title: str = Field(min_length=4, max_length=240)
    description: str = Field(default="", max_length=4000)
    service_name: str = Field(min_length=2, max_length=120)
    signal_name: str = Field(default="manual", max_length=120)
    severity: IncidentSeverity = "MEDIUM"
    is_simulated: bool = False


class IncidentStatusUpdateRequest(BaseModel):
    """Explicit status transition request."""

    status: IncidentStatus
    reason: str = Field(default="", max_length=1000)


class IncidentSeverityUpdateRequest(BaseModel):
    """Explicit severity update request."""

    severity: IncidentSeverity
    reason: str = Field(default="", max_length=1000)


class IncidentAssignRequest(BaseModel):
    """Assign an incident to a user."""

    user_id: str = Field(min_length=1, max_length=36)


class IncidentNoteCreateRequest(BaseModel):
    """Attach an investigation note to an incident."""

    content: str = Field(min_length=1, max_length=4000)


class IncidentResolveRequest(BaseModel):
    """Resolve an incident with a required resolution summary."""

    resolution_summary: str = Field(min_length=5, max_length=4000)


class IncidentEventResponse(BaseModel):
    """Auditable lifecycle event on an incident."""

    id: str
    incident_id: str
    event_type: str
    actor_id: str | None
    from_status: str | None
    to_status: str | None
    message: str
    payload: dict[str, Any]
    created_at: datetime


class IncidentNoteResponse(BaseModel):
    """Investigation note attached to an incident."""

    id: str
    incident_id: str
    author_id: str | None
    author_email: str
    content: str
    created_at: datetime


class IncidentSummaryResponse(BaseModel):
    """Summary item for incident list views."""

    id: str
    title: str
    service_id: str
    service_name: str
    signal_name: str
    severity: str
    status: str
    assigned_to_id: str | None
    assigned_to_email: str | None = None
    anomaly_count: int
    first_detected_at: datetime
    last_detected_at: datetime
    updated_at: datetime
    is_simulated: bool


class IncidentDetailResponse(BaseModel):
    """Full incident detail with correlated anomalies, events, and notes."""

    id: str
    title: str
    description: str
    service_id: str
    service_name: str
    signal_name: str
    severity: str
    status: str
    dedup_key: str
    assigned_to_id: str | None
    assigned_to_email: str | None = None
    acknowledged_at: datetime | None
    resolved_at: datetime | None
    closed_at: datetime | None
    resolution_summary: str
    first_detected_at: datetime
    last_detected_at: datetime
    correlation_metadata: dict[str, Any]
    is_simulated: bool
    created_at: datetime
    updated_at: datetime
    anomalies: list[AnomalyResponse]
    events: list[IncidentEventResponse]
    notes: list[IncidentNoteResponse]


class IncidentOverviewStats(BaseModel):
    """Live aggregate counts for the Incident Overview dashboard."""

    total_active: int
    open_count: int
    acknowledged_count: int
    investigating_count: int
    resolved_count: int
    closed_count: int
    critical_active: int
    high_active: int
    recent_anomalies_count: int
