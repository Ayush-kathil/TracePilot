"""Allowlisted remediation action registry with strict parameter validation."""

from dataclasses import dataclass, field
from typing import Any


class ActionRegistryError(ValueError):
    """Raised when an action is unregistered, non-executable, or has invalid parameters."""


@dataclass(frozen=True)
class RegisteredAction:
    """Immutable definition of an allowlisted remediation operation."""

    name: str
    description: str
    min_risk_category: str
    executable: bool
    required_permissions: tuple[str, ...]
    allowed_params: tuple[str, ...] = field(default_factory=tuple)
    timeout_seconds: float = 10.0
    rollback_action: str | None = None
    rollback_strategy: str = "No automated rollback; manual verification required."
    verification_metrics: tuple[str, ...] = ("http_request_duration_ms", "error_rate")


ACTION_REGISTRY: dict[str, RegisteredAction] = {
    "RESTART_SERVICE": RegisteredAction(
        name="RESTART_SERVICE",
        description="Perform a controlled restart of the target simulated service.",
        min_risk_category="MEDIUM",
        executable=True,
        required_permissions=("admin", "sre"),
        allowed_params=("grace_period_seconds",),
        timeout_seconds=15.0,
        rollback_action="RESTORE_SIMULATED_CONFIGURATION",
        rollback_strategy="Restore pre-restart configuration snapshot if health degrades.",
        verification_metrics=("http_request_duration_ms", "memory_usage_bytes", "error_rate"),
    ),
    "SCALE_SERVICE": RegisteredAction(
        name="SCALE_SERVICE",
        description="Scale target simulated service replicas to absorb load.",
        min_risk_category="HIGH",
        executable=True,
        required_permissions=("admin", "sre"),
        allowed_params=("replicas",),
        timeout_seconds=15.0,
        rollback_action="SCALE_SERVICE",
        rollback_strategy="Scale replicas back to previous replica count.",
        verification_metrics=("cpu_usage_percent", "http_request_duration_ms"),
    ),
    "CLEAR_SIMULATED_CACHE": RegisteredAction(
        name="CLEAR_SIMULATED_CACHE",
        description="Flush in-memory cache on the target simulated service.",
        min_risk_category="LOW",
        executable=True,
        required_permissions=("admin", "sre", "engineer"),
        allowed_params=("cache_namespace",),
        timeout_seconds=10.0,
        rollback_action=None,
        rollback_strategy="Cache repopulates naturally; no rollback required.",
        verification_metrics=("http_request_duration_ms",),
    ),
    "REDUCE_SIMULATED_TRAFFIC": RegisteredAction(
        name="REDUCE_SIMULATED_TRAFFIC",
        description="Throttle synthetic request rate to relieve simulated overload.",
        min_risk_category="MEDIUM",
        executable=True,
        required_permissions=("admin", "sre"),
        allowed_params=("rate_limit_rps",),
        timeout_seconds=10.0,
        rollback_action="RESTORE_SIMULATED_CONFIGURATION",
        rollback_strategy="Restore previous traffic rate configuration.",
        verification_metrics=(
            "http_requests_total",
            "cpu_usage_percent",
            "http_request_duration_ms",
        ),
    ),
    "RESTORE_SIMULATED_CONFIGURATION": RegisteredAction(
        name="RESTORE_SIMULATED_CONFIGURATION",
        description="Restore last-known-good configuration on the target simulated service.",
        min_risk_category="MEDIUM",
        executable=True,
        required_permissions=("admin", "sre"),
        allowed_params=("config_version",),
        timeout_seconds=15.0,
        rollback_action="RESTORE_SIMULATED_CONFIGURATION",
        rollback_strategy="Re-apply prior configuration snapshot.",
        verification_metrics=("error_rate", "http_request_duration_ms"),
    ),
    "RESET_SIMULATED_FAILURE": RegisteredAction(
        name="RESET_SIMULATED_FAILURE",
        description="Clear active synthetic fault injection on the target simulated service.",
        min_risk_category="MEDIUM",
        executable=True,
        required_permissions=("admin", "sre"),
        allowed_params=("scenario_name",),
        timeout_seconds=10.0,
        rollback_action=None,
        rollback_strategy="Re-trigger scenario manually if further fault testing is needed.",
        verification_metrics=(
            "database_connection_count",
            "error_rate",
            "http_request_duration_ms",
        ),
    ),
    "MANUAL_INTERVENTION_REQUIRED": RegisteredAction(
        name="MANUAL_INTERVENTION_REQUIRED",
        description="Evidence is inconclusive or high-risk; operator must intervene manually.",
        min_risk_category="HIGH",
        executable=False,
        required_permissions=("admin", "sre"),
        allowed_params=(),
        rollback_strategy="Manual operation; no automated execution.",
    ),
    "NO_ACTION_REQUIRED": RegisteredAction(
        name="NO_ACTION_REQUIRED",
        description="No remediation action needed.",
        min_risk_category="LOW",
        executable=False,
        required_permissions=("admin", "sre", "engineer"),
        allowed_params=(),
        rollback_strategy="No action executed.",
    ),
    "CRITICAL_INFRA_CHANGE": RegisteredAction(
        name="CRITICAL_INFRA_CHANGE",
        description="Destructive or critical infrastructure change prohibited from automation.",
        min_risk_category="CRITICAL",
        executable=False,
        required_permissions=("admin",),
        allowed_params=(),
        rollback_strategy="Prohibited from automated execution.",
    ),
}


def get_registered_action(action_name: str) -> RegisteredAction:
    """Return RegisteredAction or raise ActionRegistryError if unknown."""
    action = ACTION_REGISTRY.get(action_name)
    if action is None:
        raise ActionRegistryError(
            f"Action '{action_name}' is not in the allowlisted remediation registry"
        )
    return action


def validate_action_parameters(action_name: str, parameters: dict[str, Any]) -> dict[str, Any]:
    """Validate parameter keys and types against the registered action allowlist."""
    action = get_registered_action(action_name)
    unknown = set(parameters.keys()) - set(action.allowed_params)
    if unknown:
        raise ActionRegistryError(
            f"Disallowed parameters {sorted(unknown)} for action '{action_name}'"
        )
    cleaned: dict[str, Any] = {}
    for key, val in parameters.items():
        if key in {"grace_period_seconds", "replicas", "rate_limit_rps"}:
            if not isinstance(val, int) or val < 1 or val > 10000:
                raise ActionRegistryError(f"Parameter '{key}' must be an integer in [1, 10000]")
        elif isinstance(val, str) and len(val) > 120:
            raise ActionRegistryError(f"Parameter '{key}' exceeds max length 120")
        cleaned[key] = val
    return cleaned
