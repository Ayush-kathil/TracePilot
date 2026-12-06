"""Bounded async simulator controller routing all synthetic telemetry through ingestion."""

import asyncio
import contextlib
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from app.core.logging import get_logger
from app.db.session import get_session_factory
from app.simulator.generator import generate_tick_telemetry
from app.simulator.scenarios import SCENARIOS
from app.telemetry.ingestion import ingest_logs, ingest_metrics, ingest_traces

logger = get_logger(__name__)


@dataclass
class SimulatorState:
    """Observable runtime state of the synthetic simulator."""

    running: bool = False
    mode: str = "idle"
    active_scenario: str | None = None
    execution_id: str | None = None
    intensity: float = 1.0
    seed: int = 42
    started_at: datetime | None = None
    ends_at: datetime | None = None
    ticks_emitted: int = 0
    last_error: str | None = None


class SimulatorManager:
    """Manages bounded background scenario execution and manual ticks."""

    def __init__(self) -> None:
        self.state = SimulatorState()
        self._task: asyncio.Task[None] | None = None
        self._lock = asyncio.Lock()

    async def emit_single_tick(
        self,
        *,
        scenario_name: str | None = None,
        intensity: float = 1.0,
        seed: int = 42,
        execution_id: str | None = None,
        db: object | None = None,
    ) -> dict[str, int]:
        """Generate one telemetry tick and route it through the real ingestion pipeline."""
        from sqlalchemy.ext.asyncio import AsyncSession

        logs, metrics, spans = generate_tick_telemetry(
            scenario_name=scenario_name,
            intensity=intensity,
            tick_index=self.state.ticks_emitted,
            seed=seed,
            execution_id=execution_id,
        )
        if isinstance(db, AsyncSession):
            log_res = await ingest_logs(db, logs)
            metric_res = await ingest_metrics(db, metrics)
            span_res = await ingest_traces(db, spans)
            await db.flush()
        else:
            factory = get_session_factory()
            async with factory() as session:
                log_res = await ingest_logs(session, logs)
                metric_res = await ingest_metrics(session, metrics)
                span_res = await ingest_traces(session, spans)
                await session.commit()

        self.state.ticks_emitted += 1
        return {
            "logs_accepted": log_res.accepted,
            "metrics_accepted": metric_res.accepted,
            "spans_accepted": span_res.accepted,
        }

    async def start_scenario(
        self,
        scenario_name: str,
        *,
        duration_seconds: int | None = None,
        intensity: float = 1.0,
        seed: int = 42,
    ) -> SimulatorState:
        """Start a named failure scenario in a bounded background task."""
        if scenario_name not in SCENARIOS:
            raise KeyError(f"Unknown scenario '{scenario_name}'")

        async with self._lock:
            if self.state.running and self.state.active_scenario is not None:
                raise RuntimeError(
                    f"Scenario '{self.state.active_scenario}' is already running"
                )

            definition = SCENARIOS[scenario_name]
            duration = duration_seconds or definition.default_duration_seconds
            now = datetime.now(UTC)
            execution_id = str(uuid.uuid4())

            self.state = SimulatorState(
                running=True,
                mode="scenario",
                active_scenario=scenario_name,
                execution_id=execution_id,
                intensity=intensity,
                seed=seed,
                started_at=now,
                ends_at=now + timedelta(seconds=duration),
                ticks_emitted=0,
                last_error=None,
            )

            # Emit an immediate tick so telemetry is available right away
            await self.emit_single_tick(
                scenario_name=scenario_name,
                intensity=intensity,
                seed=seed,
                execution_id=execution_id,
            )

            self._task = asyncio.create_task(
                self._run_loop(scenario_name, duration, intensity, seed, execution_id)
            )
            return self.state

    async def _run_loop(
        self,
        scenario_name: str,
        duration_seconds: int,
        intensity: float,
        seed: int,
        execution_id: str,
    ) -> None:
        deadline = datetime.now(UTC) + timedelta(seconds=duration_seconds)
        try:
            while datetime.now(UTC) < deadline and self.state.running:
                await asyncio.sleep(2.0)
                if not self.state.running:
                    break
                await self.emit_single_tick(
                    scenario_name=scenario_name,
                    intensity=intensity,
                    seed=seed,
                    execution_id=execution_id,
                )
        except asyncio.CancelledError:
            pass
        except Exception as exc:
            self.state.last_error = str(exc)
            logger.exception("simulator_loop_error", scenario=scenario_name)
        finally:
            self.state.running = False
            self.state.mode = "idle"
            self.state.active_scenario = None

    async def stop(self) -> SimulatorState:
        """Stop any running simulator scenario cleanly."""
        async with self._lock:
            self.state.running = False
            if self._task is not None and not self._task.done():
                self._task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await self._task
            self._task = None
            self.state.mode = "idle"
            self.state.active_scenario = None
            return self.state


simulator_manager = SimulatorManager()
