"""Validated incident lifecycle state machine and severity ordering."""

VALID_TRANSITIONS: dict[str, set[str]] = {
    "OPEN": {"ACKNOWLEDGED", "INVESTIGATING", "RESOLVED", "CLOSED"},
    "ACKNOWLEDGED": {"INVESTIGATING", "RESOLVED", "CLOSED"},
    "INVESTIGATING": {"RESOLVED", "CLOSED"},
    "RESOLVED": {"OPEN", "CLOSED"},
    "CLOSED": set(),
}

SEVERITY_RANK: dict[str, int] = {
    "INFO": 0,
    "LOW": 1,
    "MEDIUM": 2,
    "HIGH": 3,
    "CRITICAL": 4,
}


class InvalidIncidentTransitionError(ValueError):
    """Raised when an incident status transition violates lifecycle rules."""


def validate_transition(current_status: str, target_status: str) -> None:
    """Validate that moving from current_status to target_status is permitted."""
    if current_status == target_status:
        raise InvalidIncidentTransitionError(
            f"Incident is already in '{current_status}' status"
        )
    allowed = VALID_TRANSITIONS.get(current_status, set())
    if target_status not in allowed:
        raise InvalidIncidentTransitionError(
            f"Invalid transition from '{current_status}' to '{target_status}'"
        )


def map_anomaly_to_incident_severity(anomaly_severity: str) -> str:
    """Map 5-tier anomaly severity to 4-tier incident severity."""
    if anomaly_severity == "INFO":
        return "LOW"
    if anomaly_severity in {"LOW", "MEDIUM", "HIGH", "CRITICAL"}:
        return anomaly_severity
    return "MEDIUM"


def max_severity(sev_a: str, sev_b: str) -> str:
    """Return the higher of two severity levels."""
    return sev_a if SEVERITY_RANK.get(sev_a, 0) >= SEVERITY_RANK.get(sev_b, 0) else sev_b
