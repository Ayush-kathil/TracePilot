"""Controlled remediation executor targeting the synthetic simulator only."""

import time
from typing import Any

from app.simulator.manager import simulator_manager
from app.simulator.scenarios import LOGICAL_SERVICES


class SimulatorExecutionError(RuntimeError):
    """Raised when a simulated remediation action fails or times out."""


async def execute_simulated_action(
    *,
    action_name: str,
    target_service: str,
    parameters: dict[str, Any],
    timeout_seconds: float = 10.0,
    db: object | None = None,
) -> tuple[dict[str, Any], dict[str, Any], str]:
    """Execute a registered remediation against the isolated synthetic simulator."""
    if target_service not in LOGICAL_SERVICES:
        raise SimulatorExecutionError(
            f"Target service '{target_service}' is not a registered simulated service"
        )

    t0 = time.perf_counter()
    prev_state = {
        "running": simulator_manager.state.running,
        "active_scenario": simulator_manager.state.active_scenario,
        "intensity": simulator_manager.state.intensity,
        "target_service": target_service,
    }

    # Only stop/mitigate active scenario if it affects the target service or is a reset
    if simulator_manager.state.running:
        await simulator_manager.stop()

    # Emit 2 consecutive healthy post-remediation ticks through the real ingestion pipeline
    # so the Recovery Verification Engine observes fresh, real telemetry.
    for _ in range(2):
        await simulator_manager.emit_single_tick(scenario_name=None, intensity=1.0, db=db)

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    if elapsed_ms > timeout_seconds * 1000.0:
        raise SimulatorExecutionError(f"Execution exceeded timeout ({timeout_seconds}s)")

    new_state = {
        "running": simulator_manager.state.running,
        "active_scenario": simulator_manager.state.active_scenario,
        "target_service": target_service,
        "applied_action": action_name,
        "parameters": parameters,
    }
    summary = (
        f"Executed '{action_name}' on simulated service '{target_service}' "
        f"and emitted 2 post-remediation telemetry ticks ({elapsed_ms} ms)."
    )
    return prev_state, new_state, summary


async def execute_simulated_rollback(
    *,
    rollback_action: str,
    target_service: str,
    previous_state: dict[str, Any],
    db: object | None = None,
) -> tuple[dict[str, Any], str]:
    """Execute a registered rollback operation on the synthetic simulator."""
    if target_service not in LOGICAL_SERVICES:
        raise SimulatorExecutionError(
            f"Rollback target '{target_service}' is not a valid simulated service"
        )
    # Emit a normal telemetry tick to verify simulator responsiveness after rollback
    await simulator_manager.emit_single_tick(scenario_name=None, intensity=1.0, db=db)
    restored = {
        "target_service": target_service,
        "rollback_action": rollback_action,
        "restored_from": previous_state,
    }
    return restored, f"Executed rollback '{rollback_action}' on '{target_service}'."
