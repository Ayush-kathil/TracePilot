"""Unit tests for remediation action registry, parameter validation, and risk assessment."""

import pytest

from app.remediation.registry import (
    ActionRegistryError,
    get_registered_action,
    validate_action_parameters,
)
from app.remediation.risk import assess_remediation_risk


def test_action_registry_and_parameter_validation() -> None:
    act = get_registered_action("RESTART_SERVICE")
    assert act.executable is True
    assert validate_action_parameters("RESTART_SERVICE", {"grace_period_seconds": 5}) == {
        "grace_period_seconds": 5
    }

    with pytest.raises(ActionRegistryError):
        get_registered_action("rm -rf /")

    with pytest.raises(ActionRegistryError):
        validate_action_parameters("RESTART_SERVICE", {"shell_cmd": "whoami"})

    with pytest.raises(ActionRegistryError):
        validate_action_parameters("RESTART_SERVICE", {"grace_period_seconds": -5})


def test_deterministic_risk_assessment() -> None:
    low = assess_remediation_risk(
        action_name="CLEAR_SIMULATED_CACHE",
        incident_severity="LOW",
        evidence_confidence=0.95,
        prior_failed_attempts=0,
    )
    assert low.risk_category == "LOW"
    assert 0.0 < low.risk_score < 0.30

    high = assess_remediation_risk(
        action_name="SCALE_SERVICE",
        incident_severity="CRITICAL",
        evidence_confidence=0.5,
        prior_failed_attempts=1,
    )
    assert high.risk_category in {"HIGH", "CRITICAL"}
    assert "base(" in high.rationale

    crit = assess_remediation_risk(
        action_name="CRITICAL_INFRA_CHANGE",
        incident_severity="HIGH",
        evidence_confidence=0.9,
    )
    assert crit.risk_category == "CRITICAL"
