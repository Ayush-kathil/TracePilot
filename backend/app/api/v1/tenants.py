"""Multi-tenant organization, project, credential, and integration health endpoints."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.tenants.schemas import (
    ConnectionVerificationResponse,
    CredentialCreate,
    CredentialCreatedResponse,
    CredentialResponse,
    CredentialRotateRequest,
    IntegrationOverviewItem,
    OrganizationCreate,
    OrganizationResponse,
    ProjectCreate,
    ProjectHealthResponse,
    ProjectResponse,
    SecurityEventResponse,
)
from app.tenants.service import (
    create_organization,
    create_project,
    create_project_credential,
    get_project_health,
    list_integrations_overview,
    list_organization_projects,
    list_project_credentials,
    list_project_security_events,
    list_user_organizations,
    require_project_membership,
    revoke_project_credential,
    rotate_project_credential,
    verify_project_connection,
)

router = APIRouter(tags=["tenants & integrations"])


@router.get("/organizations", response_model=list[OrganizationResponse])
async def list_organizations_endpoint(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[OrganizationResponse]:
    """List organizations the current user belongs to."""
    return await list_user_organizations(db, current_user)


@router.post(
    "/organizations", response_model=OrganizationResponse, status_code=status.HTTP_201_CREATED
)
async def create_organization_endpoint(
    payload: OrganizationCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OrganizationResponse:
    """Create a new tenant organization owned by the current user."""
    org = await create_organization(db, current_user, name=payload.name, slug=payload.slug)
    await db.commit()
    return org


@router.get("/organizations/{org_id}/projects", response_model=list[ProjectResponse])
async def list_projects_endpoint(
    org_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ProjectResponse]:
    """List projects in an organization (membership enforced)."""
    return await list_organization_projects(db, current_user, org_id)


@router.post(
    "/organizations/{org_id}/projects",
    response_model=ProjectResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_project_endpoint(
    org_id: str,
    payload: ProjectCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ProjectResponse:
    """Create an environment-scoped project inside an organization."""
    proj = await create_project(
        db,
        current_user,
        org_id,
        name=payload.name,
        environment=payload.environment,
        description=payload.description,
    )
    await db.commit()
    return proj


@router.get("/projects/{project_id}", response_model=ProjectResponse)
async def get_project_endpoint(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ProjectResponse:
    """Fetch project metadata (membership enforced)."""
    project, _org, _member = await require_project_membership(db, current_user, project_id)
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


@router.get("/projects/{project_id}/health", response_model=ProjectHealthResponse)
async def get_project_health_endpoint(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ProjectHealthResponse:
    """Return real connection health, signal counts, and daily quota usage."""
    return await get_project_health(db, current_user, project_id)


@router.get("/projects/{project_id}/credentials", response_model=list[CredentialResponse])
async def list_credentials_endpoint(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[CredentialResponse]:
    """List ingestion credential metadata for a project (never exposes plaintext)."""
    return await list_project_credentials(db, current_user, project_id)


@router.post(
    "/projects/{project_id}/credentials",
    response_model=CredentialCreatedResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_credential_endpoint(
    project_id: str,
    payload: CredentialCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CredentialCreatedResponse:
    """Generate a new project-scoped ingestion token (shown ONCE)."""
    cred = await create_project_credential(
        db,
        current_user,
        project_id,
        name=payload.name,
        description=payload.description,
        expires_in_days=payload.expires_in_days,
    )
    await db.commit()
    return cred


@router.post(
    "/projects/{project_id}/credentials/{cred_id}/rotate",
    response_model=CredentialCreatedResponse,
)
async def rotate_credential_endpoint(
    project_id: str,
    cred_id: str,
    payload: CredentialRotateRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CredentialCreatedResponse:
    """Revoke an existing credential and issue a replacement token (shown ONCE)."""
    days = payload.expires_in_days if payload is not None else 90
    cred = await rotate_project_credential(
        db, current_user, project_id, cred_id, expires_in_days=days
    )
    await db.commit()
    return cred


@router.post(
    "/projects/{project_id}/credentials/{cred_id}/revoke",
    response_model=CredentialResponse,
)
async def revoke_credential_endpoint(
    project_id: str,
    cred_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CredentialResponse:
    """Revoke an ingestion credential immediately."""
    cred = await revoke_project_credential(db, current_user, project_id, cred_id)
    await db.commit()
    return cred


@router.get(
    "/projects/{project_id}/security-events",
    response_model=list[SecurityEventResponse],
)
async def list_security_events_endpoint(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[SecurityEventResponse]:
    """List recent ingestion security events for a project."""
    return await list_project_security_events(db, current_user, project_id)


@router.post(
    "/projects/{project_id}/verify-connection",
    response_model=ConnectionVerificationResponse,
)
async def verify_connection_endpoint(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ConnectionVerificationResponse:
    """Verify real telemetry persistence and credential health for a project."""
    return await verify_project_connection(db, current_user, project_id)


@router.get(
    "/integrations/overview",
    response_model=list[IntegrationOverviewItem],
)
async def integrations_overview_endpoint(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[IntegrationOverviewItem]:
    """List all project integrations and real connection status for the current user."""
    return await list_integrations_overview(db, current_user)
