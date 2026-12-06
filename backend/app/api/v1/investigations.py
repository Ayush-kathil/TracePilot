"""Investigation management REST API endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_roles
from app.db.session import get_db
from app.incidents.models import Incident
from app.investigation.models import Investigation
from app.investigation.orchestrator import run_investigation_workflow
from app.investigation.schemas import (
    InvestigationCreateRequest,
    InvestigationDetailResponse,
    InvestigationEvidenceResponse,
    InvestigationFindingResponse,
    InvestigationReportResponse,
    InvestigationSummaryResponse,
)
from app.investigation.service import (
    build_investigation_report,
    cancel_investigation,
    create_investigation,
    get_investigation_detail,
    list_investigations,
)
from app.models.audit import AuditLog
from app.models.user import User
from app.schemas.common import PaginatedResponse

router = APIRouter(tags=["investigations"])


async def _get_investigation_or_404(db: AsyncSession, investigation_id: str) -> Investigation:
    inv = (
        await db.execute(select(Investigation).where(Investigation.id == investigation_id))
    ).scalar_one_or_none()
    if inv is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Investigation '{investigation_id}' not found",
        )
    return inv


@router.post(
    "/incidents/{incident_id}/investigations",
    response_model=InvestigationDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_incident_investigation(
    incident_id: str,
    payload: InvestigationCreateRequest | None = None,
    current_user: User = Depends(require_roles("admin", "sre", "engineer")),
    db: AsyncSession = Depends(get_db),
) -> InvestigationDetailResponse:
    """Create and optionally run an evidence-grounded investigation for an incident."""
    inc = (
        await db.execute(select(Incident).where(Incident.id == incident_id))
    ).scalar_one_or_none()
    if inc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Incident '{incident_id}' not found",
        )

    req = payload or InvestigationCreateRequest()
    inv = await create_investigation(
        db,
        incident=inc,
        actor=current_user,
        auto_run=req.auto_run,
        lookback_minutes=req.lookback_minutes,
    )
    detail = await get_investigation_detail(db, inv.id)
    assert detail is not None
    return detail


@router.get("/investigations", response_model=PaginatedResponse[InvestigationSummaryResponse])
async def list_investigations_endpoint(
    incident_id: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[InvestigationSummaryResponse]:
    """List investigations with optional incident and status filtering."""
    return await list_investigations(
        db,
        incident_id=incident_id,
        status_filter=status_filter,
        limit=limit,
        offset=offset,
    )


@router.get("/investigations/{investigation_id}", response_model=InvestigationDetailResponse)
async def get_investigation_endpoint(
    investigation_id: str,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> InvestigationDetailResponse:
    """Get complete investigation workspace details."""
    detail = await get_investigation_detail(db, investigation_id)
    if detail is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Investigation '{investigation_id}' not found",
        )
    return detail


@router.post("/investigations/{investigation_id}/run", response_model=InvestigationDetailResponse)
async def run_investigation_endpoint(
    investigation_id: str,
    lookback_minutes: int = Query(default=60, ge=5, le=1440),
    current_user: User = Depends(require_roles("admin", "sre", "engineer")),
    db: AsyncSession = Depends(get_db),
) -> InvestigationDetailResponse:
    """Execute a PENDING investigation workflow."""
    inv = await _get_investigation_or_404(db, investigation_id)
    if inv.status not in {"PENDING", "FAILED"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Investigation in '{inv.status}' status cannot be re-run",
        )
    await run_investigation_workflow(db, inv, lookback_minutes=lookback_minutes)
    db.add(
        AuditLog(
            actor_id=current_user.id,
            action="investigation.executed",
            resource_type="investigation",
            resource_id=inv.id,
            details={"status": inv.status, "mode": inv.mode},
        )
    )
    detail = await get_investigation_detail(db, inv.id)
    assert detail is not None
    return detail


@router.post(
    "/investigations/{investigation_id}/cancel", response_model=InvestigationDetailResponse
)
async def cancel_investigation_endpoint(
    investigation_id: str,
    current_user: User = Depends(require_roles("admin", "sre", "engineer")),
    db: AsyncSession = Depends(get_db),
) -> InvestigationDetailResponse:
    """Cancel a PENDING or RUNNING investigation."""
    inv = await _get_investigation_or_404(db, investigation_id)
    try:
        await cancel_investigation(db, inv, actor=current_user)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    detail = await get_investigation_detail(db, inv.id)
    assert detail is not None
    return detail


@router.get(
    "/investigations/{investigation_id}/evidence",
    response_model=list[InvestigationEvidenceResponse],
)
async def get_investigation_evidence(
    investigation_id: str,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[InvestigationEvidenceResponse]:
    """List verified evidence items collected for an investigation."""
    detail = await get_investigation_detail(db, investigation_id)
    if detail is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Investigation '{investigation_id}' not found",
        )
    return detail.evidence


@router.get(
    "/investigations/{investigation_id}/findings",
    response_model=list[InvestigationFindingResponse],
)
async def get_investigation_findings(
    investigation_id: str,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[InvestigationFindingResponse]:
    """List structured findings for an investigation."""
    detail = await get_investigation_detail(db, investigation_id)
    if detail is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Investigation '{investigation_id}' not found",
        )
    return detail.findings


@router.get(
    "/investigations/{investigation_id}/report",
    response_model=InvestigationReportResponse,
)
async def get_investigation_report(
    investigation_id: str,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> InvestigationReportResponse:
    """Return a structured investigation report."""
    report = await build_investigation_report(db, investigation_id)
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Investigation '{investigation_id}' not found",
        )
    return report
