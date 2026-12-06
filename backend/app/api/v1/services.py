"""Monitored service catalog endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_roles
from app.db.session import get_db
from app.models.audit import AuditLog
from app.models.service import Service
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.service import ServiceCreate, ServiceResponse

router = APIRouter(prefix="/services", tags=["services"])


@router.get("", response_model=PaginatedResponse[ServiceResponse])
async def list_services(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[ServiceResponse]:
    """List registered monitored services with pagination."""
    total_result = await db.execute(select(func.count()).select_from(Service))
    total = int(total_result.scalar_one())

    result = await db.execute(
        select(Service).order_by(Service.name.asc()).limit(limit).offset(offset)
    )
    items = [
        ServiceResponse(
            id=svc.id,
            name=svc.name,
            environment=svc.environment,
            owner_team=svc.owner_team,
            tier=svc.tier,
            health_status=svc.health_status,
            description=svc.description,
            created_at=svc.created_at,
            updated_at=svc.updated_at,
        )
        for svc in result.scalars().all()
    ]
    return PaginatedResponse[ServiceResponse](
        items=items, total=total, limit=limit, offset=offset
    )


@router.post("", response_model=ServiceResponse, status_code=status.HTTP_201_CREATED)
async def create_service(
    payload: ServiceCreate,
    current_user: User = Depends(require_roles("admin", "sre", "engineer")),
    db: AsyncSession = Depends(get_db),
) -> ServiceResponse:
    """Register a new monitored service."""
    existing = await db.execute(select(Service).where(Service.name == payload.name))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Service '{payload.name}' is already registered",
        )

    service = Service(
        name=payload.name,
        environment=payload.environment,
        owner_team=payload.owner_team,
        tier=payload.tier,
        description=payload.description,
    )
    db.add(service)
    await db.flush()
    db.add(
        AuditLog(
            actor_id=current_user.id,
            action="service.created",
            resource_type="service",
            resource_id=service.id,
            details={"name": service.name, "environment": service.environment},
        )
    )
    await db.flush()
    await db.refresh(service)
    return ServiceResponse(
        id=service.id,
        name=service.name,
        environment=service.environment,
        owner_team=service.owner_team,
        tier=service.tier,
        health_status=service.health_status,
        description=service.description,
        created_at=service.created_at,
        updated_at=service.updated_at,
    )
