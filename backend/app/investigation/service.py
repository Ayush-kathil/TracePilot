"""Investigation persistence, query, and lifecycle management service."""

from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.incidents.models import Incident, IncidentEvent
from app.investigation.models import (
    Investigation,
    InvestigationEvidence,
    InvestigationFinding,
    InvestigationRootCause,
    InvestigationStep,
)
from app.investigation.orchestrator import run_investigation_workflow
from app.investigation.providers.base import LLMProvider
from app.investigation.schemas import (
    InvestigationDetailResponse,
    InvestigationEvidenceResponse,
    InvestigationFindingResponse,
    InvestigationReportResponse,
    InvestigationRootCauseResponse,
    InvestigationStepResponse,
    InvestigationSummaryResponse,
)
from app.models.audit import AuditLog
from app.models.user import User
from app.schemas.common import PaginatedResponse


async def create_investigation(
    db: AsyncSession,
    *,
    incident: Incident,
    actor: User,
    auto_run: bool = True,
    lookback_minutes: int = 60,
    llm_provider_override: LLMProvider | None = None,
) -> Investigation:
    """Create a new investigation for an incident and optionally run it immediately."""
    inv = Investigation(
        incident_id=incident.id,
        status="PENDING",
        triggered_by_id=actor.id,
    )
    db.add(inv)
    await db.flush()

    db.add(
        IncidentEvent(
            incident_id=incident.id,
            event_type="investigation_started",
            actor_id=actor.id,
            message=f"Investigation {inv.id} initiated by {actor.email}",
            payload={"investigation_id": inv.id},
        )
    )
    db.add(
        AuditLog(
            actor_id=actor.id,
            action="investigation.created",
            resource_type="investigation",
            resource_id=inv.id,
            details={"incident_id": incident.id, "auto_run": auto_run},
        )
    )
    await db.flush()

    if auto_run:
        await run_investigation_workflow(
            db,
            inv,
            lookback_minutes=lookback_minutes,
            llm_provider_override=llm_provider_override,
        )
    return inv


async def list_investigations(
    db: AsyncSession,
    *,
    incident_id: str | None = None,
    status_filter: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> PaginatedResponse[InvestigationSummaryResponse]:
    """List investigations with filtering and pagination."""
    stmt = select(Investigation)
    count_stmt = select(func.count()).select_from(Investigation)

    filters = []
    if incident_id:
        filters.append(Investigation.incident_id == incident_id)
    if status_filter:
        filters.append(Investigation.status == status_filter.upper())

    if filters:
        stmt = stmt.where(*filters)
        count_stmt = count_stmt.where(*filters)

    total = int((await db.execute(count_stmt)).scalar_one())
    rows = (
        await db.execute(
            stmt.order_by(Investigation.created_at.desc()).limit(limit).offset(offset)
        )
    ).scalars().all()

    items = [
        InvestigationSummaryResponse(
            id=r.id,
            incident_id=r.incident_id,
            status=r.status,
            mode=r.mode,
            provider_name=r.provider_name,
            model_name=r.model_name,
            summary=r.summary,
            step_count=r.step_count,
            tool_call_count=r.tool_call_count,
            llm_call_count=r.llm_call_count,
            duration_ms=r.duration_ms,
            started_at=r.started_at,
            completed_at=r.completed_at,
            created_at=r.created_at,
        )
        for r in rows
    ]
    return PaginatedResponse[InvestigationSummaryResponse](
        items=items, total=total, limit=limit, offset=offset
    )


async def get_investigation_detail(
    db: AsyncSession, investigation_id: str
) -> InvestigationDetailResponse | None:
    """Hydrate complete investigation with steps, evidence, findings, and root causes."""
    inv = (
        await db.execute(select(Investigation).where(Investigation.id == investigation_id))
    ).scalar_one_or_none()
    if inv is None:
        return None

    steps = (
        await db.execute(
            select(InvestigationStep)
            .where(InvestigationStep.investigation_id == inv.id)
            .order_by(InvestigationStep.step_index.asc())
        )
    ).scalars().all()

    evidence = (
        await db.execute(
            select(InvestigationEvidence)
            .where(InvestigationEvidence.investigation_id == inv.id)
            .order_by(InvestigationEvidence.relevance_score.desc())
        )
    ).scalars().all()

    findings = (
        await db.execute(
            select(InvestigationFinding)
            .where(InvestigationFinding.investigation_id == inv.id)
            .order_by(InvestigationFinding.rank.asc())
        )
    ).scalars().all()

    root_causes = (
        await db.execute(
            select(InvestigationRootCause)
            .where(InvestigationRootCause.investigation_id == inv.id)
            .order_by(InvestigationRootCause.rank.asc())
        )
    ).scalars().all()

    return InvestigationDetailResponse(
        id=inv.id,
        incident_id=inv.incident_id,
        status=inv.status,
        mode=inv.mode,
        provider_name=inv.provider_name,
        model_name=inv.model_name,
        summary=inv.summary,
        observed_symptoms=inv.observed_symptoms,
        affected_services=inv.affected_services,
        contributing_factors=inv.contributing_factors,
        recommended_steps=inv.recommended_steps,
        uncertainty_notes=inv.uncertainty_notes,
        error_message=inv.error_message,
        step_count=inv.step_count,
        tool_call_count=inv.tool_call_count,
        llm_call_count=inv.llm_call_count,
        duration_ms=inv.duration_ms,
        started_at=inv.started_at,
        completed_at=inv.completed_at,
        created_at=inv.created_at,
        steps=[
            InvestigationStepResponse(
                id=s.id,
                step_index=s.step_index,
                step_name=s.step_name,
                status=s.status,
                summary=s.summary,
                tool_calls=s.tool_calls,
                duration_ms=s.duration_ms,
                created_at=s.created_at,
            )
            for s in steps
        ],
        evidence=[
            InvestigationEvidenceResponse(
                id=e.id,
                evidence_type=e.evidence_type,
                source_record_id=e.source_record_id,
                service_name=e.service_name,
                timestamp=e.timestamp,
                attributes=e.attributes,
                relevance_explanation=e.relevance_explanation,
                retrieval_method=e.retrieval_method,
                relevance_score=e.relevance_score,
            )
            for e in evidence
        ],
        findings=[
            InvestigationFindingResponse(
                id=f.id,
                category=f.category,
                title=f.title,
                description=f.description,
                supporting_evidence_ids=f.supporting_evidence_ids,
                contradicting_evidence_ids=f.contradicting_evidence_ids,
                confidence=f.confidence,
                rank=f.rank,
            )
            for f in findings
        ],
        root_causes=[
            InvestigationRootCauseResponse(
                id=rc.id,
                hypothesis=rc.hypothesis,
                affected_component=rc.affected_component,
                supporting_evidence_ids=rc.supporting_evidence_ids,
                contradicting_evidence_ids=rc.contradicting_evidence_ids,
                reasoning_summary=rc.reasoning_summary,
                confidence_category=rc.confidence_category,
                confidence_score=rc.confidence_score,
                validation_required=rc.validation_required,
                rank=rc.rank,
            )
            for rc in root_causes
        ],
    )


async def build_investigation_report(
    db: AsyncSession, investigation_id: str
) -> InvestigationReportResponse | None:
    """Build a structured report for an investigation."""
    detail = await get_investigation_detail(db, investigation_id)
    if detail is None:
        return None
    return InvestigationReportResponse(
        investigation_id=detail.id,
        incident_id=detail.incident_id,
        status=detail.status,
        mode=detail.mode,
        summary=detail.summary,
        affected_services=detail.affected_services,
        observed_symptoms=detail.observed_symptoms,
        root_causes=detail.root_causes,
        recommended_steps=detail.recommended_steps,
        uncertainty_notes=detail.uncertainty_notes,
        evidence_count=len(detail.evidence),
        generated_at=detail.completed_at,
    )


async def cancel_investigation(
    db: AsyncSession, investigation: Investigation, *, actor: User
) -> Investigation:
    """Cancel a PENDING or RUNNING investigation."""
    if investigation.status in {"COMPLETED", "FAILED", "CANCELLED"}:
        raise ValueError(f"Cannot cancel investigation in '{investigation.status}' status")
    investigation.status = "CANCELLED"
    investigation.completed_at = datetime.now(UTC)
    db.add(
        AuditLog(
            actor_id=actor.id,
            action="investigation.cancelled",
            resource_type="investigation",
            resource_id=investigation.id,
        )
    )
    await db.flush()
    return investigation
