"""Pydantic v2 schemas for investigations, evidence, findings, root causes, and RAG."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

InvestigationStatus = Literal[
    "PENDING", "RUNNING", "COMPLETED", "PARTIAL", "FAILED", "CANCELLED"
]
EvidenceType = Literal[
    "LOG",
    "METRIC",
    "TRACE",
    "ANOMALY",
    "INCIDENT",
    "DOCUMENTATION",
    "HISTORICAL_FINDING",
]
FindingCategory = Literal[
    "CONFIRMED_OBSERVATION",
    "STRONG_HYPOTHESIS",
    "WEAK_HYPOTHESIS",
    "UNKNOWN_INFORMATION",
]
ConfidenceCategory = Literal["HIGH", "MEDIUM", "LOW", "INSUFFICIENT_EVIDENCE"]


class InvestigationCreateRequest(BaseModel):
    """Optional parameters when initiating an incident investigation."""

    auto_run: bool = True
    lookback_minutes: int = Field(default=60, ge=5, le=1440)


class InvestigationStepResponse(BaseModel):
    """Single step in the bounded investigation workflow."""

    id: str
    step_index: int
    step_name: str
    status: str
    summary: str
    tool_calls: int
    duration_ms: float
    created_at: datetime


class InvestigationEvidenceResponse(BaseModel):
    """Verified evidence record attached to an investigation."""

    id: str
    evidence_type: str
    source_record_id: str
    service_name: str
    timestamp: datetime
    attributes: dict[str, Any]
    relevance_explanation: str
    retrieval_method: str
    relevance_score: float


class InvestigationFindingResponse(BaseModel):
    """Structured finding with evidence citations."""

    id: str
    category: str
    title: str
    description: str
    supporting_evidence_ids: list[str]
    contradicting_evidence_ids: list[str]
    confidence: float | None
    rank: int


class InvestigationRootCauseResponse(BaseModel):
    """Ranked root-cause hypothesis grounded in verified evidence."""

    id: str
    hypothesis: str
    affected_component: str
    supporting_evidence_ids: list[str]
    contradicting_evidence_ids: list[str]
    reasoning_summary: str
    confidence_category: str
    confidence_score: float
    validation_required: str
    rank: int


class InvestigationSummaryResponse(BaseModel):
    """Summary entry for investigation list views."""

    id: str
    incident_id: str
    status: str
    mode: str
    provider_name: str
    model_name: str
    summary: str
    step_count: int
    tool_call_count: int
    llm_call_count: int
    duration_ms: float
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime


class InvestigationDetailResponse(BaseModel):
    """Complete investigation workspace payload."""

    id: str
    incident_id: str
    status: str
    mode: str
    provider_name: str
    model_name: str
    summary: str
    observed_symptoms: list[str]
    affected_services: list[str]
    contributing_factors: list[str]
    recommended_steps: list[str]
    uncertainty_notes: str
    error_message: str
    step_count: int
    tool_call_count: int
    llm_call_count: int
    duration_ms: float
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    steps: list[InvestigationStepResponse]
    evidence: list[InvestigationEvidenceResponse]
    findings: list[InvestigationFindingResponse]
    root_causes: list[InvestigationRootCauseResponse]


class InvestigationReportResponse(BaseModel):
    """Structured report summary for an investigation."""

    investigation_id: str
    incident_id: str
    status: str
    mode: str
    summary: str
    affected_services: list[str]
    observed_symptoms: list[str]
    root_causes: list[InvestigationRootCauseResponse]
    recommended_steps: list[str]
    uncertainty_notes: str
    evidence_count: int
    generated_at: datetime | None


class KnowledgeDocumentResponse(BaseModel):
    """Uploaded knowledge document metadata."""

    id: str
    title: str
    filename: str
    content_type: str
    service_name: str
    sha256: str
    size_bytes: int
    chunk_count: int
    status: str
    created_at: datetime
    updated_at: datetime


class KnowledgeSearchRequest(BaseModel):
    """Semantic search query against the knowledge base."""

    query: str = Field(min_length=2, max_length=500)
    service_name: str | None = None
    top_k: int = Field(default=5, ge=1, le=20)
    min_score: float = Field(default=0.1, ge=0.0, le=1.0)


class KnowledgeSearchHit(BaseModel):
    """Source-attributed chunk returned from RAG search."""

    chunk_id: str
    document_id: str
    document_title: str
    filename: str
    service_name: str
    chunk_index: int
    score: float
    content: str
