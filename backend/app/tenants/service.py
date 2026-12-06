"""Multi-tenant organization, project, credential, and health business logic."""

import hashlib
import re
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.audit import AuditLog
from app.models.service import Service
from app.models.user import User
from app.tenants.models import (
    IngestionRecord,
    IntegrationCredential,
    IntegrationSecurityEvent,
    Organization,
    OrganizationMember,
    Project,
)
from app.tenants.schemas import (
    ConnectionVerificationResponse,
    CredentialCreatedResponse,
    CredentialResponse,
    IntegrationOverviewItem,
    OrganizationResponse,
    ProjectHealthResponse,
    ProjectResponse,
    SecurityEventResponse,
)

INGEST_TOKEN_PREFIX = "tp_ing_"  # noqa: S105


def slugify(value: str) -> str:
    """Convert a display name into a URL-safe lowercase slug."""
    cleaned = re.sub(r"[^a-z0-9]+", "-", value.strip().lower()).strip("-")
    return cleaned or f"item-{secrets.token_hex(3)}"


def hash_ingestion_token(plaintext_token: str) -> str:
    """Compute SHA-256 hex digest of an ingestion token."""
    return hashlib.sha256(plaintext_token.encode("utf-8")).hexdigest()


def generate_ingestion_token() -> tuple[str, str, str]:
    """Generate (plaintext_token, key_prefix, token_hash) using CSPRNG."""
    secret_part = secrets.token_urlsafe(30)
    plaintext = f"{INGEST_TOKEN_PREFIX}{secret_part}"
    prefix = plaintext[:14]
    token_hash = hash_ingestion_token(plaintext)
    return plaintext, prefix, token_hash


async def require_org_membership(
    db: AsyncSession,
    user: User,
    organization_id: str,
    *,
    allowed_roles: set[str] | None = None,
) -> tuple[Organization, OrganizationMember]:
    """Verify the user is a member of the organization (prevents cross-tenant IDOR)."""
    stmt = (
        select(Organization, OrganizationMember)
        .join(OrganizationMember, OrganizationMember.organization_id == Organization.id)
        .where(
            Organization.id == organization_id,
            OrganizationMember.user_id == user.id,
        )
    )
    row = (await db.execute(stmt)).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organization not found",
        )
    org, member = row
    if allowed_roles is not None and member.role not in allowed_roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient organization permissions",
        )
    return org, member


async def require_project_membership(
    db: AsyncSession,
    user: User,
    project_id: str,
    *,
    allowed_roles: set[str] | None = None,
) -> tuple[Project, Organization, OrganizationMember]:
    """Verify the user belongs to the project's owning organization."""
    stmt = (
        select(Project, Organization, OrganizationMember)
        .join(Organization, Organization.id == Project.organization_id)
        .join(OrganizationMember, OrganizationMember.organization_id == Organization.id)
        .where(
            Project.id == project_id,
            OrganizationMember.user_id == user.id,
        )
    )
    row = (await db.execute(stmt)).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )
    project, org, member = row
    if allowed_roles is not None and member.role not in allowed_roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient project permissions",
        )
    return project, org, member


async def list_user_organizations(db: AsyncSession, user: User) -> list[OrganizationResponse]:
    """Return all organizations the authenticated user belongs to."""
    stmt = (
        select(Organization, OrganizationMember.role)
        .join(OrganizationMember, OrganizationMember.organization_id == Organization.id)
        .where(OrganizationMember.user_id == user.id)
        .order_by(Organization.created_at.asc())
    )
    rows = (await db.execute(stmt)).all()
    return [
        OrganizationResponse(
            id=org.id,
            name=org.name,
            slug=org.slug,
            plan=org.plan,
            daily_quota_events=org.daily_quota_events,
            role=role,
            created_at=org.created_at,
        )
        for org, role in rows
    ]


async def create_organization(
    db: AsyncSession, user: User, *, name: str, slug: str | None = None
) -> OrganizationResponse:
    """Create an organization and assign the creator as owner."""
    settings = get_settings()
    base_slug = slug or slugify(name)
    candidate = base_slug
    existing = (
        await db.execute(select(Organization.id).where(Organization.slug == candidate))
    ).scalar_one_or_none()
    if existing is not None:
        candidate = f"{base_slug}-{secrets.token_hex(2)}"

    org = Organization(
        name=name.strip(),
        slug=candidate,
        plan="standard",
        daily_quota_events=settings.otlp_default_daily_quota,
    )
    db.add(org)
    await db.flush()

    member = OrganizationMember(
        organization_id=org.id,
        user_id=user.id,
        role="owner",
    )
    db.add(member)
    db.add(
        AuditLog(
            actor_id=user.id,
            action="organization_created",
            resource_type="organization",
            resource_id=org.id,
            details={"name": org.name, "slug": org.slug},
        )
    )
    await db.flush()
    return OrganizationResponse(
        id=org.id,
        name=org.name,
        slug=org.slug,
        plan=org.plan,
        daily_quota_events=org.daily_quota_events,
        role="owner",
        created_at=org.created_at,
    )


async def list_organization_projects(
    db: AsyncSession, user: User, organization_id: str
) -> list[ProjectResponse]:
    """List projects belonging to an organization the user is a member of."""
    await require_org_membership(db, user, organization_id)
    stmt = (
        select(Project)
        .where(Project.organization_id == organization_id)
        .order_by(Project.created_at.desc())
    )
    projects = (await db.execute(stmt)).scalars().all()
    return [
        ProjectResponse(
            id=p.id,
            organization_id=p.organization_id,
            name=p.name,
            slug=p.slug,
            environment=p.environment,
            description=p.description,
            is_active=p.is_active,
            created_at=p.created_at,
        )
        for p in projects
    ]


async def create_project(
    db: AsyncSession,
    user: User,
    organization_id: str,
    *,
    name: str,
    environment: str,
    description: str,
) -> ProjectResponse:
    """Create a project within an organization."""
    await require_org_membership(
        db, user, organization_id, allowed_roles={"owner", "admin", "member"}
    )
    base_slug = slugify(name)
    existing = (
        await db.execute(
            select(Project.id).where(
                Project.organization_id == organization_id,
                Project.slug == base_slug,
            )
        )
    ).scalar_one_or_none()
    slug = f"{base_slug}-{secrets.token_hex(2)}" if existing is not None else base_slug

    project = Project(
        organization_id=organization_id,
        name=name.strip(),
        slug=slug,
        environment=environment.strip().lower(),
        description=description.strip(),
        is_active=True,
    )
    db.add(project)
    await db.flush()
    db.add(
        AuditLog(
            actor_id=user.id,
            action="project_created",
            resource_type="project",
            resource_id=project.id,
            details={"organization_id": organization_id, "environment": project.environment},
        )
    )
    await db.flush()
    return ProjectResponse(
        id=project.id,
        organization_id=project.organization_id,
        name=project.name,
        slug=project.slug,
        environment=project.environment,
        description=project.description,
        is_active=project.is_active,
        created_at=project.created_at,
    )


def _to_credential_response(cred: IntegrationCredential) -> CredentialResponse:
    return CredentialResponse(
        id=cred.id,
        organization_id=cred.organization_id,
        project_id=cred.project_id,
        name=cred.name,
        description=cred.description,
        key_prefix=cred.key_prefix,
        scopes=cred.scopes,
        is_active=cred.is_active,
        expires_at=cred.expires_at,
        revoked_at=cred.revoked_at,
        last_used_at=cred.last_used_at,
        ingested_events_count=cred.ingested_events_count,
        created_at=cred.created_at,
    )


async def list_project_credentials(
    db: AsyncSession, user: User, project_id: str
) -> list[CredentialResponse]:
    """List ingestion credential metadata for a project (never exposes secrets)."""
    await require_project_membership(db, user, project_id)
    stmt = (
        select(IntegrationCredential)
        .where(IntegrationCredential.project_id == project_id)
        .order_by(IntegrationCredential.created_at.desc())
    )
    creds = (await db.execute(stmt)).scalars().all()
    return [_to_credential_response(c) for c in creds]


async def create_project_credential(
    db: AsyncSession,
    user: User,
    project_id: str,
    *,
    name: str,
    description: str,
    expires_in_days: int | None,
) -> CredentialCreatedResponse:
    """Create a project-scoped ingestion credential and return plaintext token ONCE."""
    project, _org, _member = await require_project_membership(
        db, user, project_id, allowed_roles={"owner", "admin", "member"}
    )
    plaintext, prefix, token_hash = generate_ingestion_token()
    expires_at = (
        datetime.now(UTC) + timedelta(days=expires_in_days) if expires_in_days is not None else None
    )

    cred = IntegrationCredential(
        organization_id=project.organization_id,
        project_id=project.id,
        name=name.strip(),
        description=description.strip(),
        key_prefix=prefix,
        token_hash=token_hash,
        scopes="ingest",
        is_active=True,
        expires_at=expires_at,
        created_by=user.id,
    )
    db.add(cred)
    await db.flush()
    db.add(
        AuditLog(
            actor_id=user.id,
            action="ingestion_credential_created",
            resource_type="integration_credential",
            resource_id=cred.id,
            details={"project_id": project.id, "key_prefix": prefix},
        )
    )
    await db.flush()
    return CredentialCreatedResponse(
        **_to_credential_response(cred).model_dump(),
        plaintext_token=plaintext,
    )


async def rotate_project_credential(
    db: AsyncSession,
    user: User,
    project_id: str,
    credential_id: str,
    *,
    expires_in_days: int | None,
) -> CredentialCreatedResponse:
    """Revoke an existing credential and issue a replacement token shown ONCE."""
    project, _org, _member = await require_project_membership(
        db, user, project_id, allowed_roles={"owner", "admin", "member"}
    )
    cred = (
        await db.execute(
            select(IntegrationCredential).where(
                IntegrationCredential.id == credential_id,
                IntegrationCredential.project_id == project.id,
            )
        )
    ).scalar_one_or_none()
    if cred is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Credential not found")

    now = datetime.now(UTC)
    cred.is_active = False
    cred.revoked_at = now

    plaintext, prefix, token_hash = generate_ingestion_token()
    expires_at = (
        now + timedelta(days=expires_in_days) if expires_in_days is not None else None
    )
    new_cred = IntegrationCredential(
        organization_id=project.organization_id,
        project_id=project.id,
        name=cred.name,
        description=cred.description,
        key_prefix=prefix,
        token_hash=token_hash,
        scopes=cred.scopes,
        is_active=True,
        expires_at=expires_at,
        created_by=user.id,
    )
    db.add(new_cred)
    await db.flush()
    db.add(
        AuditLog(
            actor_id=user.id,
            action="ingestion_credential_rotated",
            resource_type="integration_credential",
            resource_id=new_cred.id,
            details={"project_id": project.id, "previous_credential_id": cred.id},
        )
    )
    await db.flush()
    return CredentialCreatedResponse(
        **_to_credential_response(new_cred).model_dump(),
        plaintext_token=plaintext,
    )


async def revoke_project_credential(
    db: AsyncSession,
    user: User,
    project_id: str,
    credential_id: str,
) -> CredentialResponse:
    """Revoke an active ingestion credential immediately."""
    project, _org, _member = await require_project_membership(
        db, user, project_id, allowed_roles={"owner", "admin", "member"}
    )
    cred = (
        await db.execute(
            select(IntegrationCredential).where(
                IntegrationCredential.id == credential_id,
                IntegrationCredential.project_id == project.id,
            )
        )
    ).scalar_one_or_none()
    if cred is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Credential not found")

    if cred.is_active:
        cred.is_active = False
        cred.revoked_at = datetime.now(UTC)
        db.add(
            AuditLog(
                actor_id=user.id,
                action="ingestion_credential_revoked",
                resource_type="integration_credential",
                resource_id=cred.id,
                details={"project_id": project.id},
            )
        )
        await db.flush()
    return _to_credential_response(cred)


async def get_project_health(
    db: AsyncSession, user: User, project_id: str
) -> ProjectHealthResponse:
    """Compute real connection health and ingestion usage for a project."""
    project, org, _member = await require_project_membership(db, user, project_id)
    settings = get_settings()
    now = datetime.now(UTC)
    freshness_cutoff = now - timedelta(seconds=settings.otlp_freshness_window_seconds)
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

    # Signal counts
    signal_rows = (
        await db.execute(
            select(
                IngestionRecord.signal_type,
                func.coalesce(func.sum(IngestionRecord.accepted_count), 0),
            )
            .where(IngestionRecord.project_id == project.id)
            .group_by(IngestionRecord.signal_type)
        )
    ).all()
    counts = {str(sig): int(total) for sig, total in signal_rows}
    logs_received = counts.get("logs", 0)
    metrics_received = counts.get("metrics", 0)
    traces_received = counts.get("traces", 0)

    last_telemetry_at = (
        await db.execute(
            select(func.max(IngestionRecord.created_at)).where(
                IngestionRecord.project_id == project.id,
                IngestionRecord.accepted_count > 0,
            )
        )
    ).scalar_one_or_none()

    last_heartbeat_at = (
        await db.execute(
            select(func.max(IngestionRecord.created_at)).where(
                IngestionRecord.project_id == project.id
            )
        )
    ).scalar_one_or_none()

    daily_usage_events = int(
        (
            await db.execute(
                select(func.coalesce(func.sum(IngestionRecord.accepted_count), 0)).where(
                    IngestionRecord.organization_id == org.id,
                    IngestionRecord.created_at >= day_start,
                )
            )
        ).scalar_one()
    )

    failed_requests_count = int(
        (
            await db.execute(
                select(func.count())
                .select_from(IngestionRecord)
                .where(
                    IngestionRecord.project_id == project.id,
                    IngestionRecord.status.in_(["rejected", "error"]),
                )
            )
        ).scalar_one()
    )

    active_credentials_count = int(
        (
            await db.execute(
                select(func.count())
                .select_from(IntegrationCredential)
                .where(
                    IntegrationCredential.project_id == project.id,
                    IntegrationCredential.is_active.is_(True),
                )
            )
        ).scalar_one()
    )

    connected_services = list(
        (
            await db.execute(
                select(Service.name)
                .where(Service.project_id == project.id)
                .order_by(Service.name.asc())
            )
        )
        .scalars()
        .all()
    )

    error_records = (
        await db.execute(
            select(IngestionRecord.error_message)
            .where(
                IngestionRecord.project_id == project.id,
                IngestionRecord.error_message.is_not(None),
            )
            .order_by(IngestionRecord.created_at.desc())
            .limit(5)
        )
    ).scalars().all()
    sec_errors = (
        await db.execute(
            select(IntegrationSecurityEvent.detail)
            .where(IntegrationSecurityEvent.project_id == project.id)
            .order_by(IntegrationSecurityEvent.created_at.desc())
            .limit(5)
        )
    ).scalars().all()
    recent_errors = [str(e) for e in [*error_records, *sec_errors] if e][:10]

    # Ensure timezone-aware comparison even on SQLite naive datetimes
    if last_telemetry_at is not None and last_telemetry_at.tzinfo is None:
        last_telemetry_at = last_telemetry_at.replace(tzinfo=UTC)
    if last_heartbeat_at is not None and last_heartbeat_at.tzinfo is None:
        last_heartbeat_at = last_heartbeat_at.replace(tzinfo=UTC)

    connected = last_telemetry_at is not None and last_telemetry_at >= freshness_cutoff

    return ProjectHealthResponse(
        project_id=project.id,
        organization_id=project.organization_id,
        connected=connected,
        status="connected" if connected else "disconnected",
        freshness_window_seconds=settings.otlp_freshness_window_seconds,
        last_telemetry_at=last_telemetry_at,
        last_heartbeat_at=last_heartbeat_at,
        logs_received=logs_received,
        metrics_received=metrics_received,
        traces_received=traces_received,
        total_ingested_events=logs_received + metrics_received + traces_received,
        daily_usage_events=daily_usage_events,
        daily_quota_events=org.daily_quota_events,
        failed_requests_count=failed_requests_count,
        active_credentials_count=active_credentials_count,
        connected_services=connected_services,
        recent_errors=recent_errors,
    )


async def list_project_security_events(
    db: AsyncSession, user: User, project_id: str
) -> list[SecurityEventResponse]:
    """Return recent security events for a project."""
    await require_project_membership(db, user, project_id)
    rows = (
        await db.execute(
            select(IntegrationSecurityEvent)
            .where(IntegrationSecurityEvent.project_id == project_id)
            .order_by(IntegrationSecurityEvent.created_at.desc())
            .limit(50)
        )
    ).scalars().all()
    return [
        SecurityEventResponse(
            id=r.id,
            event_type=r.event_type,
            severity=r.severity,
            detail=r.detail,
            client_ip=r.client_ip,
            created_at=r.created_at,
        )
        for r in rows
    ]


async def verify_project_connection(
    db: AsyncSession, user: User, project_id: str
) -> ConnectionVerificationResponse:
    """Verify connection state strictly from persisted telemetry and security events."""
    health = await get_project_health(db, user, project_id)
    sec_events = await list_project_security_events(db, user, project_id)

    persisted_signals = {
        "logs": health.logs_received,
        "metrics": health.metrics_received,
        "traces": health.traces_received,
    }
    available_signals = [sig for sig, count in persisted_signals.items() if count > 0]

    if health.connected:
        status_code = "CONNECTED"
        message = "Connection verified and telemetry persisted in TracePilot."
    elif health.active_credentials_count == 0 or (
        sec_events
        and sec_events[0].event_type in {"invalid_token", "revoked_token", "expired_token"}
    ):
        status_code = "INVALID_CREDENTIAL"
        message = (
            "No active ingestion credential or recent authentication failure detected. "
            "Generate or rotate your tp_ing_ key."
        )
    elif health.failed_requests_count > 0 and health.total_ingested_events == 0:
        status_code = "INGESTION_ERROR"
        message = "Ingestion requests were rejected. Check recent errors and payload format."
    else:
        status_code = "WAITING_FOR_DATA"
        message = "Project and credentials are configured, but no telemetry has arrived yet."

    return ConnectionVerificationResponse(
        project_id=project_id,
        status=status_code,
        connected=health.connected,
        message=message,
        persisted_signals=persisted_signals,
        available_signals=available_signals,
        last_telemetry_at=health.last_telemetry_at,
        connected_services=health.connected_services,
        recent_errors=health.recent_errors,
        checked_at=datetime.now(UTC),
    )


async def list_integrations_overview(
    db: AsyncSession, user: User
) -> list[IntegrationOverviewItem]:
    """List all projects across the user's organizations with real connection health."""
    orgs = await list_user_organizations(db, user)
    items: list[IntegrationOverviewItem] = []
    for org in orgs:
        projects = await list_organization_projects(db, user, org.id)
        for proj in projects:
            health = await get_project_health(db, user, proj.id)
            avail = []
            if health.logs_received > 0:
                avail.append("logs")
            if health.metrics_received > 0:
                avail.append("metrics")
            if health.traces_received > 0:
                avail.append("traces")
            items.append(
                IntegrationOverviewItem(
                    organization_id=org.id,
                    organization_name=org.name,
                    project_id=proj.id,
                    project_name=proj.name,
                    project_slug=proj.slug,
                    environment=proj.environment,
                    connected=health.connected,
                    status="CONNECTED" if health.connected else "WAITING_FOR_DATA",
                    last_telemetry_at=health.last_telemetry_at,
                    available_signals=avail,
                    connected_services=health.connected_services,
                    active_credentials_count=health.active_credentials_count,
                    total_ingested_events=health.total_ingested_events,
                )
            )
    return items
