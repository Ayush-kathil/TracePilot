"""Deterministic remediation risk assessment engine."""

from dataclasses import dataclass

from app.remediation.registry import get_registered_action

RISK_ORDER = {"LOW": 1, "MEDIUM": 2, "HIGH": 3, "CRITICAL": 4}
BASE_RISK_SCORES = {"LOW": 0.15, "MEDIUM": 0.45, "HIGH": 0.72, "CRITICAL": 0.95}
SEVERITY_WEIGHTS = {"LOW": 0.0, "MEDIUM": 0.04, "HIGH": 0.08, "CRITICAL": 0.12}


@dataclass(frozen=True)
class RiskAssessment:
    """Deterministic risk score, category, and documented formula rationale."""

    risk_category: str
    risk_score: float
    rationale: str


def assess_remediation_risk(
    *,
    action_name: str,
    incident_severity: str,
    evidence_confidence: float,
    prior_failed_attempts: int = 0,
) -> RiskAssessment:
    """Calculate deterministic risk score in [0, 1] and enforce minimum action risk."""
    action = get_registered_action(action_name)
    base = BASE_RISK_SCORES[action.min_risk_category]
    sev_w = SEVERITY_WEIGHTS.get(incident_severity.upper(), 0.04)
    conf_clamped = max(0.0, min(1.0, evidence_confidence))
    conf_penalty = round((1.0 - conf_clamped) * 0.15, 4)
    fail_penalty = round(min(0.15, max(0, prior_failed_attempts) * 0.075), 4)

    score = round(min(1.0, base + sev_w + conf_penalty + fail_penalty), 3)

    if score >= 0.85:
        computed_cat = "CRITICAL"
    elif score >= 0.60:
        computed_cat = "HIGH"
    elif score >= 0.30:
        computed_cat = "MEDIUM"
    else:
        computed_cat = "LOW"

    # Never downgrade below the action's intrinsic minimum risk category
    final_cat = (
        computed_cat
        if RISK_ORDER[computed_cat] >= RISK_ORDER[action.min_risk_category]
        else action.min_risk_category
    )

    rationale = (
        f"base({action.min_risk_category})={base:.2f} + severity({incident_severity})={sev_w:.2f} "
        f"+ uncertainty_penalty={conf_penalty:.2f} + prior_failures={fail_penalty:.2f} "
        f"= {score:.3f} ({final_cat})"
    )
    return RiskAssessment(risk_category=final_cat, risk_score=score, rationale=rationale)
