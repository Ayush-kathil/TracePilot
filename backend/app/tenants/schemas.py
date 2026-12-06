"""Pydantic schemas for organizations, projects, credentials, and connection health."""

from datetime import datetime

from pydantic import BaseModel, Field


class OrganizationCreate(BaseModel):
    """Request to create a new tenant organization."""

    name: str = Field(min_length=2, max_length=120)
    slug: str | None = Field(default=None, min_length=2, max_length=120, pattern=r"^[a-z0-9-]+$")


class OrganizationResponse(BaseModel):
    """Organization summary returned to authenticated members."""

    id: str
    name: str
    slug: str
    plan: str
    daily_quota_events: int
    role: str
    created_at: datetime


class ProjectCreate(BaseModel):
    """Request to create an environment-scoped project inside an organization."""

    name: str = Field(min_length=2, max_length=120)
    environment: str = Field(default="production", min_length=2, max_length=50)
    description: str = Field(default="", max_length=500)


class ProjectResponse(BaseModel):
    """Project metadata."""

    id: str
    organization_id: str
    name: str
    slug: str
    environment: str
    description: str
    is_active: bool
    created_at: datetime


class CredentialCreate(BaseModel):
    """Request to generate a new project-scoped ingestion credential."""

    name: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=500)
    expires_in_days: int | None = Field(default=90, ge=1, le=365)


class CredentialRotateRequest(BaseModel):
    """Optional expiration override when rotating an ingestion credential."""

    expires_in_days: int | None = Field(default=90, ge=1, le=365)


class CredentialResponse(BaseModel):
    """Ingestion credential metadata (never includes plaintext or hash)."""

    id: str
    organization_id: str
    project_id: str
    name: str
    description: str
    key_prefix: str
    scopes: str
    is_active: bool
    expires_at: datetime | None
    revoked_at: datetime | None
    last_used_at: datetime | None
    ingested_events_count: int
    created_at: datetime


class CredentialCreatedResponse(CredentialResponse):
    """Returned ONCE upon creation or rotation with the plaintext ingestion token."""

    plaintext_token: str


class SecurityEventResponse(BaseModel):
    """Security event recorded for a project's ingestion gateway."""

    id: str
    event_type: str
    severity: str
    detail: str
    client_ip: str
    created_at: datetime


class ProjectHealthResponse(BaseModel):
    """Real connection health and usage metrics for a project."""

    project_id: str
    organization_id: str
    connected: bool
    status: str
    freshness_window_seconds: int
    last_telemetry_at: datetime | None
    last_heartbeat_at: datetime | None
    logs_received: int
    metrics_received: int
    traces_received: int
    total_ingested_events: int
    daily_usage_events: int
    daily_quota_events: int
    failed_requests_count: int
    active_credentials_count: int
    connected_services: list[str]
    recent_errors: list[str]


class ConnectionVerificationResponse(BaseModel):
    """Real connection verification result grounded in persisted telemetry."""

    project_id: str
    status: str
    connected: bool
    message: str
    persisted_signals: dict[str, int]
    available_signals: list[str]
    last_telemetry_at: datetime | None
    connected_services: list[str]
    recent_errors: list[str]
    checked_at: datetime


class IntegrationOverviewItem(BaseModel):
    """Summary card for a connected or configured project integration."""

    organization_id: str
    organization_name: str
    project_id: str
    project_name: str
    project_slug: str
    environment: str
    connected: bool
    status: str
    last_telemetry_at: datetime | None
    available_signals: list[str]
    connected_services: list[str]
    active_credentials_count: int
    total_ingested_events: int
