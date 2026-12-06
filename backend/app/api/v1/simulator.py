"""Simulator Control API endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_roles
from app.db.session import get_db
from app.models.audit import AuditLog
from app.models.user import User
from app.simulator.manager import simulator_manager
from app.simulator.scenarios import SCENARIOS

router = APIRouter(prefix="/simulator", tags=["simulator"])


class ScenarioInfo(BaseModel):
    """Public description of a controllable failure scenario."""

    name: str
    title: str
    description: str
    default_duration_seconds: int
    severity: str
    affected_services: list[str]


class TriggerScenarioRequest(BaseModel):
    """Parameters for triggering a synthetic failure scenario."""

    duration_seconds: int = Field(default=60, ge=5, le=300)
    intensity: float = Field(default=1.0, ge=0.5, le=3.0)
    seed: int = Field(default=42, ge=0, le=1_000_000)


class SimulatorStatusResponse(BaseModel):
    """Current runtime status of the simulator."""

    running: bool
    mode: str
    active_scenario: str | None
    execution_id: str | None
    intensity: float
    ticks_emitted: int
    last_error: str | None


@router.get("/scenarios", response_model=list[ScenarioInfo])
async def list_scenarios(
    _current_user: User = Depends(get_current_user),
) -> list[ScenarioInfo]:
    """List all supported synthetic failure scenarios."""
    return [
        ScenarioInfo(
            name=s.name,
            title=s.title,
            description=s.description,
            default_duration_seconds=s.default_duration_seconds,
            severity=s.severity,
            affected_services=list(s.affected_services),
        )
        for s in SCENARIOS.values()
    ]


@router.get("/status", response_model=SimulatorStatusResponse)
async def get_simulator_status(
    _current_user: User = Depends(get_current_user),
) -> SimulatorStatusResponse:
    """Inspect current simulator execution state."""
    st = simulator_manager.state
    return SimulatorStatusResponse(
        running=st.running,
        mode=st.mode,
        active_scenario=st.active_scenario,
        execution_id=st.execution_id,
        intensity=st.intensity,
        ticks_emitted=st.ticks_emitted,
        last_error=st.last_error,
    )


@router.post("/scenarios/{name}/trigger", response_model=SimulatorStatusResponse)
async def trigger_scenario(
    name: str,
    payload: TriggerScenarioRequest | None = None,
    current_user: User = Depends(require_roles("admin", "sre", "engineer")),
    db: AsyncSession = Depends(get_db),
) -> SimulatorStatusResponse:
    """Trigger a named failure scenario in the synthetic microservices environment."""
    req = payload or TriggerScenarioRequest()
    try:
        st = await simulator_manager.start_scenario(
            name,
            duration_seconds=req.duration_seconds,
            intensity=req.intensity,
            seed=req.seed,
        )
    except KeyError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc

    db.add(
        AuditLog(
            actor_id=current_user.id,
            action="simulator.scenario_triggered",
            resource_type="simulator",
            resource_id=st.execution_id or name,
            details={
                "scenario": name,
                "intensity": req.intensity,
                "duration": req.duration_seconds,
            },
        )
    )
    return SimulatorStatusResponse(
        running=st.running,
        mode=st.mode,
        active_scenario=st.active_scenario,
        execution_id=st.execution_id,
        intensity=st.intensity,
        ticks_emitted=st.ticks_emitted,
        last_error=st.last_error,
    )


@router.post("/tick")
async def emit_normal_tick(
    _current_user: User = Depends(require_roles("admin", "sre", "engineer")),
) -> dict[str, int]:
    """Emit a single normal-mode telemetry tick through the ingestion pipeline."""
    return await simulator_manager.emit_single_tick(scenario_name=None)


@router.post("/stop", response_model=SimulatorStatusResponse)
async def stop_simulator(
    current_user: User = Depends(require_roles("admin", "sre", "engineer")),
    db: AsyncSession = Depends(get_db),
) -> SimulatorStatusResponse:
    """Stop any currently running simulator scenario."""
    st = await simulator_manager.stop()
    db.add(
        AuditLog(
            actor_id=current_user.id,
            action="simulator.stopped",
            resource_type="simulator",
            details={"ticks_emitted": st.ticks_emitted},
        )
    )
    return SimulatorStatusResponse(
        running=st.running,
        mode=st.mode,
        active_scenario=st.active_scenario,
        execution_id=st.execution_id,
        intensity=st.intensity,
        ticks_emitted=st.ticks_emitted,
        last_error=st.last_error,
    )
