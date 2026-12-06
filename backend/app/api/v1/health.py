"""Health, readiness, and public platform status endpoints."""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.session import get_db
from app.detection.scheduler import detection_scheduler
from app.incidents.models import Incident
from app.schemas.common import HealthResponse
from app.tenants.models import IngestionRecord

router = APIRouter(tags=["health"])


class StatusComponent(BaseModel):
    """Availability status of a single platform subsystem."""

    name: str
    status: str
    detail: str


class PublicPlatformStatusResponse(BaseModel):
    """Real-time platform status derived from live health checks and DB records."""

    overall_status: str
    checked_at: datetime
    environment: str
    components: list[StatusComponent]
    active_incidents_count: int
    recent_otlp_events_24h: int


@router.get("/health", response_model=HealthResponse)
async def health_check(db: AsyncSession = Depends(get_db)) -> HealthResponse | JSONResponse:
    """Report application and database connectivity status."""
    settings = get_settings()
    db_status = "ok"
    try:
        await db.execute(text("SELECT 1"))
    except Exception:
        db_status = "error"
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=HealthResponse(
                status="degraded",
                app=settings.app_name,
                environment=settings.app_env,
                database=db_status,
            ).model_dump(),
        )

    return HealthResponse(
        status="ok",
        app=settings.app_name,
        environment=settings.app_env,
        database=db_status,
    )


@router.get("/api/v1/platform/status", response_model=PublicPlatformStatusResponse)
async def public_platform_status(
    db: AsyncSession = Depends(get_db),
) -> PublicPlatformStatusResponse:
    """Return real subsystem status and non-sensitive operational metrics."""
    settings = get_settings()
    now = datetime.now(UTC)
    db_ok = True
    active_incidents = 0
    otlp_24h = 0
    try:
        await db.execute(text("SELECT 1"))
        active_incidents = int(
            (
                await db.execute(
                    select(func.count())
                    .select_from(Incident)
                    .where(Incident.status.in_(["OPEN", "ACKNOWLEDGED", "INVESTIGATING"]))
                )
            ).scalar_one()
        )
        otlp_24h = int(
            (
                await db.execute(
                    select(func.coalesce(func.sum(IngestionRecord.accepted_count), 0))
                )
            ).scalar_one()
        )
    except Exception:
        db_ok = False

    scheduler_running = (
        detection_scheduler._task is not None and not detection_scheduler._task.done()
    )
    sched_ok = scheduler_running or not settings.detection_enabled
    components = [
        StatusComponent(
            name="Core API",
            status="operational",
            detail="FastAPI HTTP gateway responding",
        ),
        StatusComponent(
            name="Primary Database",
            status="operational" if db_ok else "outage",
            detail="Connected" if db_ok else "Database connectivity check failed",
        ),
        StatusComponent(
            name="OTLP/HTTP Ingestion Gateway",
            status="operational" if db_ok else "degraded",
            detail="Accepting /v1/traces, /v1/metrics, /v1/logs",
        ),
        StatusComponent(
            name="Anomaly Detection Scheduler",
            status="operational" if sched_ok else "degraded",
            detail=(
                f"Interval {settings.detection_interval_seconds}s"
                if settings.detection_enabled
                else "Disabled by configuration"
            ),
        ),
    ]
    overall = "operational" if db_ok else "degraded"
    return PublicPlatformStatusResponse(
        overall_status=overall,
        checked_at=now,
        environment=settings.app_env,
        components=components,
        active_incidents_count=active_incidents,
        recent_otlp_events_24h=otlp_24h,
    )
