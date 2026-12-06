"""Incident management REST API endpoints with RBAC and audit logging."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_roles
from app.db.session import get_db
from app.incidents.lifecycle import InvalidIncidentTransitionError
from app.incidents.models import Incident, IncidentEvent
from app.incidents.schemas import (
    IncidentAssignRequest,
    IncidentCreateRequest,
    IncidentDetailResponse,
    IncidentEventResponse,
    IncidentNoteCreateRequest,
    IncidentNoteResponse,
    IncidentOverviewStats,
    IncidentResolveRequest,
    IncidentSeverityUpdateRequest,
    IncidentStatusUpdateRequest,
    IncidentSummaryResponse,
)
from app.incidents.service import (
    add_incident_note,
    assign_incident,
    build_incident_summaries,
    create_manual_incident,
    get_incident_detail,
    get_incident_overview,
    transition_incident_status,
)
from app.models.audit import AuditLog
from app.models.user import User
from app.schemas.common import PaginatedResponse

router = APIRouter(prefix="/incidents", tags=["incidents"])


async def _get_incident_or_404(db: AsyncSession, incident_id: str) -> Incident:
    inc = (
        await db.execute(select(Incident).where(Incident.id == incident_id))
    ).scalar_one_or_none()
    if inc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Incident '{incident_id}' not found",
        )
    return inc


@router.get("/overview", response_model=IncidentOverviewStats)
async def incident_overview(
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> IncidentOverviewStats:
    """Return live aggregate incident and anomaly counts."""
    return await get_incident_overview(db)


@router.get("", response_model=PaginatedResponse[IncidentSummaryResponse])
async def list_incidents(
    status_filter: str | None = Query(default=None, alias="status"),
    severity: str | None = Query(default=None),
    service_name: str | None = Query(default=None),
    search: str | None = Query(default=None, max_length=200),
    is_simulated: bool | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[IncidentSummaryResponse]:
    """List incidents with filtering, search, and pagination."""
    stmt = select(Incident)
    count_stmt = select(func.count()).select_from(Incident)

    filters = []
    if status_filter:
        filters.append(Incident.status == status_filter.upper())
    if severity:
        filters.append(Incident.severity == severity.upper())
    if service_name:
        filters.append(Incident.service_name == service_name)
    if is_simulated is not None:
        filters.append(Incident.is_simulated == is_simulated)
    if search:
        filters.append(Incident.title.ilike(f"%{search}%"))

    if filters:
        stmt = stmt.where(*filters)
        count_stmt = count_stmt.where(*filters)

    total = int((await db.execute(count_stmt)).scalar_one())
    rows = list(
        (
            await db.execute(
                stmt.order_by(Incident.last_detected_at.desc()).limit(limit).offset(offset)
            )
        ).scalars().all()
    )
    items = await build_incident_summaries(db, rows)
    return PaginatedResponse[IncidentSummaryResponse](
        items=items, total=total, limit=limit, offset=offset
    )


@router.post("", response_model=IncidentDetailResponse, status_code=status.HTTP_201_CREATED)
async def create_incident(
    payload: IncidentCreateRequest,
    current_user: User = Depends(require_roles("admin", "sre", "engineer")),
    db: AsyncSession = Depends(get_db),
) -> IncidentDetailResponse:
    """Manually create a new incident."""
    inc = await create_manual_incident(
        db,
        title=payload.title,
        description=payload.description,
        service_name=payload.service_name,
        signal_name=payload.signal_name,
        severity=payload.severity,
        is_simulated=payload.is_simulated,
        actor=current_user,
    )
    detail = await get_incident_detail(db, inc.id)
    assert detail is not None
    return detail


@router.get("/{incident_id}", response_model=IncidentDetailResponse)
async def get_incident(
    incident_id: str,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> IncidentDetailResponse:
    """Return full incident details including correlated anomalies, timeline, and notes."""
    detail = await get_incident_detail(db, incident_id)
    if detail is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Incident '{incident_id}' not found",
        )
    return detail


@router.patch("/{incident_id}/status", response_model=IncidentDetailResponse)
async def update_incident_status(
    incident_id: str,
    payload: IncidentStatusUpdateRequest,
    current_user: User = Depends(require_roles("admin", "sre", "engineer")),
    db: AsyncSession = Depends(get_db),
) -> IncidentDetailResponse:
    """Transition an incident status following lifecycle state rules."""
    inc = await _get_incident_or_404(db, incident_id)
    try:
        await transition_incident_status(
            db,
            inc,
            target_status=payload.status,
            actor=current_user,
            reason=payload.reason,
        )
    except (InvalidIncidentTransitionError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    detail = await get_incident_detail(db, inc.id)
    assert detail is not None
    return detail


@router.patch("/{incident_id}/severity", response_model=IncidentDetailResponse)
async def update_incident_severity(
    incident_id: str,
    payload: IncidentSeverityUpdateRequest,
    current_user: User = Depends(require_roles("admin", "sre")),
    db: AsyncSession = Depends(get_db),
) -> IncidentDetailResponse:
    """Update incident severity and log an auditable lifecycle event."""
    inc = await _get_incident_or_404(db, incident_id)
    previous = inc.severity
    inc.severity = payload.severity
    db.add(
        IncidentEvent(
            incident_id=inc.id,
            event_type="severity_changed",
            actor_id=current_user.id,
            message=payload.reason or f"Severity updated from {previous} to {payload.severity}",
            payload={"from": previous, "to": payload.severity},
        )
    )
    db.add(
        AuditLog(
            actor_id=current_user.id,
            action="incident.severity_updated",
            resource_type="incident",
            resource_id=inc.id,
            details={"from": previous, "to": payload.severity},
        )
    )
    await db.flush()
    detail = await get_incident_detail(db, inc.id)
    assert detail is not None
    return detail


@router.post("/{incident_id}/acknowledge", response_model=IncidentDetailResponse)
async def acknowledge_incident(
    incident_id: str,
    current_user: User = Depends(require_roles("admin", "sre", "engineer")),
    db: AsyncSession = Depends(get_db),
) -> IncidentDetailResponse:
    """Acknowledge an OPEN incident."""
    inc = await _get_incident_or_404(db, incident_id)
    try:
        await transition_incident_status(
            db,
            inc,
            target_status="ACKNOWLEDGED",
            actor=current_user,
            reason=f"Acknowledged by {current_user.email}",
        )
    except InvalidIncidentTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    detail = await get_incident_detail(db, inc.id)
    assert detail is not None
    return detail


@router.post("/{incident_id}/assign", response_model=IncidentDetailResponse)
async def assign_incident_endpoint(
    incident_id: str,
    payload: IncidentAssignRequest,
    current_user: User = Depends(require_roles("admin", "sre")),
    db: AsyncSession = Depends(get_db),
) -> IncidentDetailResponse:
    """Assign an incident to a specific platform user."""
    inc = await _get_incident_or_404(db, incident_id)
    assignee = (
        await db.execute(select(User).where(User.id == payload.user_id))
    ).scalar_one_or_none()
    if assignee is None or not assignee.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assignee user not found or inactive",
        )
    await assign_incident(db, inc, assignee=assignee, actor=current_user)
    detail = await get_incident_detail(db, inc.id)
    assert detail is not None
    return detail


@router.post(
    "/{incident_id}/notes",
    response_model=IncidentNoteResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_note_endpoint(
    incident_id: str,
    payload: IncidentNoteCreateRequest,
    current_user: User = Depends(require_roles("admin", "sre", "engineer")),
    db: AsyncSession = Depends(get_db),
) -> IncidentNoteResponse:
    """Attach an investigation note to an incident."""
    inc = await _get_incident_or_404(db, incident_id)
    note = await add_incident_note(db, inc, content=payload.content, actor=current_user)
    return IncidentNoteResponse(
        id=note.id,
        incident_id=note.incident_id,
        author_id=note.author_id,
        author_email=note.author_email,
        content=note.content,
        created_at=note.created_at,
    )


@router.post("/{incident_id}/resolve", response_model=IncidentDetailResponse)
async def resolve_incident(
    incident_id: str,
    payload: IncidentResolveRequest,
    current_user: User = Depends(require_roles("admin", "sre", "engineer")),
    db: AsyncSession = Depends(get_db),
) -> IncidentDetailResponse:
    """Resolve an incident with a required resolution summary."""
    inc = await _get_incident_or_404(db, incident_id)
    try:
        await transition_incident_status(
            db,
            inc,
            target_status="RESOLVED",
            actor=current_user,
            reason=f"Resolved by {current_user.email}",
            resolution_summary=payload.resolution_summary,
        )
    except (InvalidIncidentTransitionError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    detail = await get_incident_detail(db, inc.id)
    assert detail is not None
    return detail


@router.post("/{incident_id}/close", response_model=IncidentDetailResponse)
async def close_incident(
    incident_id: str,
    current_user: User = Depends(require_roles("admin", "sre")),
    db: AsyncSession = Depends(get_db),
) -> IncidentDetailResponse:
    """Close an incident permanently."""
    inc = await _get_incident_or_404(db, incident_id)
    try:
        await transition_incident_status(
            db,
            inc,
            target_status="CLOSED",
            actor=current_user,
            reason=f"Closed by {current_user.email}",
        )
    except InvalidIncidentTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    detail = await get_incident_detail(db, inc.id)
    assert detail is not None
    return detail


@router.get("/{incident_id}/events", response_model=list[IncidentEventResponse])
async def list_incident_events(
    incident_id: str,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[IncidentEventResponse]:
    """Return auditable timeline events for an incident."""
    await _get_incident_or_404(db, incident_id)
    events = (
        await db.execute(
            select(IncidentEvent)
            .where(IncidentEvent.incident_id == incident_id)
            .order_by(IncidentEvent.created_at.desc())
        )
    ).scalars().all()
    return [
        IncidentEventResponse(
            id=e.id,
            incident_id=e.incident_id,
            event_type=e.event_type,
            actor_id=e.actor_id,
            from_status=e.from_status,
            to_status=e.to_status,
            message=e.message,
            payload=e.payload,
            created_at=e.created_at,
        )
        for e in events
    ]
