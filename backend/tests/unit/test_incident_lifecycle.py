"""Unit tests for incident lifecycle state machine and severity ordering."""

import pytest

from app.incidents.lifecycle import (
    InvalidIncidentTransitionError,
    map_anomaly_to_incident_severity,
    max_severity,
    validate_transition,
)


def test_valid_and_invalid_incident_transitions() -> None:
    validate_transition("OPEN", "ACKNOWLEDGED")
    validate_transition("OPEN", "INVESTIGATING")
    validate_transition("ACKNOWLEDGED", "RESOLVED")
    validate_transition("RESOLVED", "OPEN")  # Reopening
    validate_transition("RESOLVED", "CLOSED")

    with pytest.raises(InvalidIncidentTransitionError):
        validate_transition("OPEN", "OPEN")

    with pytest.raises(InvalidIncidentTransitionError):
        validate_transition("CLOSED", "OPEN")

    with pytest.raises(InvalidIncidentTransitionError):
        validate_transition("CLOSED", "RESOLVED")


def test_severity_mapping_and_escalation() -> None:
    assert map_anomaly_to_incident_severity("INFO") == "LOW"
    assert map_anomaly_to_incident_severity("CRITICAL") == "CRITICAL"
    assert max_severity("LOW", "HIGH") == "HIGH"
    assert max_severity("CRITICAL", "MEDIUM") == "CRITICAL"
