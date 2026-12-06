"""Authentication, rate limiting, quota enforcement, and TLS guard for OTLP ingestion."""

import time
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import UTC, datetime

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.session import get_db
from app.tenants.models import (
    IngestionRecord,
    IntegrationCredential,
    IntegrationSecurityEvent,
    Organization,
    Project,
)
from app.tenants.service import INGEST_TOKEN_PREFIX, hash_ingestion_token


@dataclass(frozen=True)
class IngestPrincipal:
    """Validated tenant and project identity derived strictly from an ingestion token."""

    organization_id: str
    project_id: str
    project_environment: str
    credential_id: str
    daily_quota_events: int
    client_ip: str


class _SlidingWindowRateLimiter:
    """Thread/async-safe in-memory per-credential sliding-window rate limiter."""

    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str, limit_per_minute: int) -> bool:
        now = time.monotonic()
        cutoff = now - 60.0
        bucket = self._buckets[key]
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if len(bucket) >= limit_per_minute:
            return False
        bucket.append(now)
        return True

    def clear(self) -> None:
        self._buckets.clear()


otlp_rate_limiter = _SlidingWindowRateLimiter()


def _extract_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()[:64]
    if request.client and request.client.host:
        return request.client.host[:64]
    return "unknown"


def _extract_ingest_token(request: Request) -> str | None:
    auth_header = request.headers.get("authorization", "")
    if auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip()
    api_key = request.headers.get("x-tracepilot-key", "").strip()
    if api_key:
        return api_key
    return None


async def _record_security_event(
    db: AsyncSession,
    *,
    event_type: str,
    severity: str,
    detail: str,
    client_ip: str,
    organization_id: str | None = None,
    project_id: str | None = None,
    credential_id: str | None = None,
) -> None:
    db.add(
        IntegrationSecurityEvent(
            organization_id=organization_id,
            project_id=project_id,
            credential_id=credential_id,
            event_type=event_type,
            severity=severity,
            detail=detail[:500],
            client_ip=client_ip,
        )
    )
    await db.commit()


async def authenticate_otlp_request(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> IngestPrincipal:
    """Authenticate an OTLP request using a project-scoped ingestion token."""
    settings = get_settings()
    client_ip = _extract_client_ip(request)

    if settings.otlp_require_tls:
        proto = request.headers.get("x-forwarded-proto", request.url.scheme).lower()
        if proto != "https":
            await _record_security_event(
                db,
                event_type="insecure_transport_blocked",
                severity="warning",
                detail="Blocked non-TLS OTLP ingestion attempt",
                client_ip=client_ip,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="TLS (HTTPS) is required for external OTLP ingestion",
            )

    token = _extract_ingest_token(request)
    if not token or not token.startswith(INGEST_TOKEN_PREFIX):
        await _record_security_event(
            db,
            event_type="invalid_token",
            severity="warning",
            detail="Missing or malformed ingestion credential",
            client_ip=client_ip,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Valid ingestion credential required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token_hash = hash_ingestion_token(token)
    stmt = (
        select(IntegrationCredential, Project, Organization)
        .join(Project, Project.id == IntegrationCredential.project_id)
        .join(Organization, Organization.id == IntegrationCredential.organization_id)
        .where(IntegrationCredential.token_hash == token_hash)
    )
    row = (await db.execute(stmt)).first()
    if row is None:
        await _record_security_event(
            db,
            event_type="invalid_token",
            severity="warning",
            detail="Unrecognized ingestion token presented",
            client_ip=client_ip,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid ingestion credential",
        )

    cred, project, org = row
    now = datetime.now(UTC)

    if not cred.is_active or cred.revoked_at is not None:
        await _record_security_event(
            db,
            event_type="revoked_token",
            severity="warning",
            detail=f"Attempted ingestion with revoked credential {cred.key_prefix}",
            client_ip=client_ip,
            organization_id=org.id,
            project_id=project.id,
            credential_id=cred.id,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Ingestion credential has been revoked",
        )

    if cred.expires_at is not None:
        expires_utc = (
            cred.expires_at if cred.expires_at.tzinfo else cred.expires_at.replace(tzinfo=UTC)
        )
        if expires_utc <= now:
            await _record_security_event(
                db,
                event_type="expired_token",
                severity="warning",
                detail=f"Attempted ingestion with expired credential {cred.key_prefix}",
                client_ip=client_ip,
                organization_id=org.id,
                project_id=project.id,
                credential_id=cred.id,
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Ingestion credential has expired",
            )

    if not project.is_active or "ingest" not in cred.scopes.split(","):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Ingestion disabled for this project or credential",
        )

    if not otlp_rate_limiter.allow(cred.id, settings.otlp_rate_limit_per_minute):
        await _record_security_event(
            db,
            event_type="rate_limit_exceeded",
            severity="warning",
            detail=f"Rate limit exceeded for credential {cred.key_prefix}",
            client_ip=client_ip,
            organization_id=org.id,
            project_id=project.id,
            credential_id=cred.id,
        )
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Ingestion rate limit exceeded",
        )

    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    daily_used = int(
        (
            await db.execute(
                select(func.coalesce(func.sum(IngestionRecord.accepted_count), 0)).where(
                    IngestionRecord.organization_id == org.id,
                    IngestionRecord.created_at >= day_start,
                )
            )
        ).scalar_one()
    )
    if daily_used >= org.daily_quota_events:
        await _record_security_event(
            db,
            event_type="daily_quota_exceeded",
            severity="error",
            detail=f"Daily event quota ({org.daily_quota_events}) exceeded for organization",
            client_ip=client_ip,
            organization_id=org.id,
            project_id=project.id,
            credential_id=cred.id,
        )
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Organization daily ingestion quota exceeded",
        )

    return IngestPrincipal(
        organization_id=org.id,
        project_id=project.id,
        project_environment=project.environment,
        credential_id=cred.id,
        daily_quota_events=org.daily_quota_events,
        client_ip=client_ip,
    )
