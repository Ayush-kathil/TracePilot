"""TracePilot FastAPI application entrypoint."""

import time
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address
from sqlalchemy.exc import OperationalError
from sqlalchemy.exc import TimeoutError as SQLTimeoutError

from app.api.v1 import (
    auth,
    detection,
    health,
    incidents,
    investigations,
    knowledge,
    otlp,
    remediation,
    services,
    simulator,
    telemetry,
    tenants,
)
from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger
from app.core.otel import configure_otel
from app.db.base import Base
from app.db.session import get_engine, get_session_factory
from app.detection.defaults import ensure_default_detection_rules
from app.detection.scheduler import detection_scheduler
from app.otlp.metrics import (
    DB_POOL_CHECKED_OUT,
    DB_POOL_SIZE,
    HTTP_REQUEST_DURATION_SECONDS,
    HTTP_REQUESTS_TOTAL,
    REDIS_AVAILABLE,
)
from app.remediation.policy import ensure_default_remediation_policies
from app.services.seed import ensure_default_roles

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
    """Initialize database schema (dev/test) and default RBAC roles on startup."""
    settings = get_settings()
    configure_logging(
        log_level=settings.log_level,
        json_format=settings.app_env != "development",
    )
    engine = get_engine()
    if settings.app_env in {"development", "test"}:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    factory = get_session_factory()
    async with factory() as session:
        await ensure_default_roles(session)
        await ensure_default_detection_rules(session)
        await ensure_default_remediation_policies(session)
        await session.commit()

    if settings.detection_enabled and settings.app_env != "test":
        detection_scheduler.start(settings.detection_interval_seconds)

    logger.info("tracepilot_started", environment=settings.app_env)
    yield
    await detection_scheduler.stop()
    await engine.dispose()
    logger.info("tracepilot_stopped")


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = get_settings()
    limiter = Limiter(
        key_func=get_remote_address,
        default_limits=[f"{settings.rate_limit_per_minute}/minute"],
    )

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description="AI-Powered Production Incident Investigation & Resolution Platform",
        lifespan=lifespan,
    )
    app.state.limiter = limiter

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.exception_handler(RateLimitExceeded)
    async def rate_limit_handler(_request: Request, _exc: RateLimitExceeded) -> JSONResponse:
        return JSONResponse(
            status_code=429,
            content={"detail": "Rate limit exceeded. Please retry later."},
        )

    @app.exception_handler(OperationalError)
    @app.exception_handler(SQLTimeoutError)
    async def db_unavailable_handler(_request: Request, _exc: Exception) -> JSONResponse:
        return JSONResponse(
            status_code=503,
            content={"detail": "Database temporarily unavailable. Please retry."},
        )

    @app.middleware("http")
    async def http_observability_middleware(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        t0 = time.perf_counter()
        response = await call_next(request)
        route = request.scope.get("route")
        route_path = getattr(route, "path", None) or "unmatched"
        HTTP_REQUESTS_TOTAL.labels(
            method=request.method,
            path=route_path,
            status_code=str(response.status_code),
        ).inc()
        HTTP_REQUEST_DURATION_SECONDS.labels(
            method=request.method,
            path=route_path,
        ).observe(time.perf_counter() - t0)
        return response

    @app.get("/metrics", include_in_schema=False)
    async def prometheus_metrics(request: Request) -> Response:
        if settings.metrics_auth_token:
            auth = request.headers.get("authorization", "")
            if auth != f"Bearer {settings.metrics_auth_token}":
                return JSONResponse(status_code=401, content={"detail": "Unauthorized"})
        elif settings.app_env == "production":
            return JSONResponse(
                status_code=403,
                content={"detail": "METRICS_AUTH_TOKEN required in production"},
            )
        pool = get_engine().pool
        checkedout = getattr(pool, "checkedout", None)
        size = getattr(pool, "size", None)
        if callable(checkedout):
            DB_POOL_CHECKED_OUT.set(float(checkedout()))
        if callable(size):
            DB_POOL_SIZE.set(float(size()))

        redis_ok = 0.0
        if settings.redis_url:
            try:
                import redis.asyncio as aioredis

                r = aioredis.from_url(settings.redis_url, socket_connect_timeout=1.0)  # type: ignore[no-untyped-call]
                await r.ping()
                await r.aclose()
                redis_ok = 1.0
            except Exception:
                redis_ok = 0.0
        REDIS_AVAILABLE.set(redis_ok)
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    app.include_router(health.router)
    app.include_router(auth.router, prefix="/api/v1")
    app.include_router(services.router, prefix="/api/v1")
    app.include_router(telemetry.router, prefix="/api/v1")
    app.include_router(simulator.router, prefix="/api/v1")
    app.include_router(detection.router, prefix="/api/v1")
    app.include_router(incidents.router, prefix="/api/v1")
    app.include_router(investigations.router, prefix="/api/v1")
    app.include_router(knowledge.router, prefix="/api/v1")
    app.include_router(remediation.router, prefix="/api/v1")
    app.include_router(tenants.router, prefix="/api/v1")
    app.include_router(otlp.router)

    configure_otel(app)

    return app


app = create_app()
