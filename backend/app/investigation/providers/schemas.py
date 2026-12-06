"""Pydantic v2 structured output schemas for LLM and deterministic RCA."""

from typing import Literal

from pydantic import BaseModel, Field


class StructuredFindingOutput(BaseModel):
    """Single structured finding citing verified evidence IDs."""

    category: Literal[
        "CONFIRMED_OBSERVATION",
        "STRONG_HYPOTHESIS",
        "WEAK_HYPOTHESIS",
        "UNKNOWN_INFORMATION",
    ]
    title: str = Field(min_length=3, max_length=240)
    description: str = Field(min_length=3, max_length=2000)
    supporting_evidence_ids: list[str] = Field(default_factory=list)
    contradicting_evidence_ids: list[str] = Field(default_factory=list)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class CandidateRootCauseOutput(BaseModel):
    """Ranked root-cause candidate grounded in evidence IDs."""

    hypothesis: str = Field(min_length=5, max_length=1500)
    affected_component: str = Field(min_length=1, max_length=120)
    supporting_evidence_ids: list[str] = Field(default_factory=list)
    contradicting_evidence_ids: list[str] = Field(default_factory=list)
    reasoning_summary: str = Field(default="", max_length=2000)
    confidence_category: Literal["HIGH", "MEDIUM", "LOW", "INSUFFICIENT_EVIDENCE"]
    confidence_score: float = Field(default=0.0, ge=0.0, le=1.0)
    validation_required: str = Field(default="", max_length=1000)


class StructuredAnalysisOutput(BaseModel):
    """Validated investigation synthesis returned by an LLM or deterministic analyzer."""

    summary: str = Field(min_length=5, max_length=3000)
    observed_symptoms: list[str] = Field(default_factory=list)
    findings: list[StructuredFindingOutput] = Field(default_factory=list)
    root_causes: list[CandidateRootCauseOutput] = Field(default_factory=list)
    contributing_factors: list[str] = Field(default_factory=list)
    recommended_diagnostic_steps: list[str] = Field(default_factory=list)
    uncertainty_notes: str = Field(default="", max_length=2000)
