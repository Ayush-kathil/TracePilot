"""Evidence-grounded Root Cause Analysis (RCA) and finding validation."""

from app.investigation.evidence import EvidenceCollector, filter_valid_evidence_ids
from app.investigation.providers.schemas import (
    CandidateRootCauseOutput,
    StructuredAnalysisOutput,
    StructuredFindingOutput,
)


def build_deterministic_analysis(
    *,
    incident_title: str,
    service_name: str,
    signal_name: str,
    collector: EvidenceCollector,
    failing_dependencies: list[str],
    metric_stats: dict[str, object],
) -> StructuredAnalysisOutput:
    """Produce transparent, evidence-grounded findings without any external LLM."""
    items = collector.items
    anom_ids = [e.id for e in items if e.evidence_type == "ANOMALY"]
    log_ids = [e.id for e in items if e.evidence_type == "LOG"]
    metric_ids = [e.id for e in items if e.evidence_type == "METRIC"]
    trace_ids = [e.id for e in items if e.evidence_type == "TRACE"]
    doc_ids = [e.id for e in items if e.evidence_type == "DOCUMENTATION"]
    hist_ids = [e.id for e in items if e.evidence_type == "HISTORICAL_FINDING"]

    telemetry_evidence_count = len(anom_ids) + len(log_ids) + len(metric_ids) + len(trace_ids)

    symptoms: list[str] = []
    findings: list[StructuredFindingOutput] = []
    root_causes: list[CandidateRootCauseOutput] = []
    factors: list[str] = []
    rec_steps: list[str] = []

    if anom_ids:
        symptoms.append(
            f"Detected {len(anom_ids)} anomaly signal(s) on {service_name} ({signal_name})"
        )
        findings.append(
            StructuredFindingOutput(
                category="CONFIRMED_OBSERVATION",
                title=f"Anomalous {signal_name} on {service_name}",
                description=(
                    f"Confirmed {len(anom_ids)} persisted anomaly record(s) triggering "
                    f"incident '{incident_title}'."
                ),
                supporting_evidence_ids=anom_ids[:5],
                confidence=1.0,
            )
        )

    if metric_stats.get("count", 0):
        mean_v = metric_stats.get("mean")
        max_v = metric_stats.get("max")
        symptoms.append(f"Metric {signal_name}: mean={mean_v}, max={max_v}")
        if metric_ids:
            findings.append(
                StructuredFindingOutput(
                    category="CONFIRMED_OBSERVATION",
                    title=f"Metric window summary for {signal_name}",
                    description=f"Observed mean={mean_v}, max={max_v} across recent window.",
                    supporting_evidence_ids=metric_ids[:3],
                    confidence=0.95,
                )
            )

    if log_ids:
        symptoms.append(f"Observed {len(log_ids)} WARNING/ERROR/CRITICAL log event(s)")
        findings.append(
            StructuredFindingOutput(
                category="CONFIRMED_OBSERVATION",
                title="Error and warning logs correlated in incident window",
                description=f"Found {len(log_ids)} elevated-severity log record(s).",
                supporting_evidence_ids=log_ids[:5],
                confidence=0.95,
            )
        )

    if trace_ids:
        symptoms.append(f"Observed {len(trace_ids)} slow or failing distributed trace span(s)")

    if telemetry_evidence_count < 2 and not log_ids and not trace_ids:
        findings.append(
            StructuredFindingOutput(
                category="UNKNOWN_INFORMATION",
                title="Insufficient telemetry to isolate root cause",
                description="Insufficient evidence to determine a probable root cause.",
                supporting_evidence_ids=anom_ids[:2] + metric_ids[:2],
                confidence=0.2,
            )
        )
        root_causes.append(
            CandidateRootCauseOutput(
                hypothesis="Insufficient evidence to determine a probable root cause.",
                affected_component=service_name,
                supporting_evidence_ids=(anom_ids + metric_ids)[:3],
                reasoning_summary=(
                    "Available logs, traces, and metrics are too sparse to confirm a causal chain."
                ),
                confidence_category="INSUFFICIENT_EVIDENCE",
                confidence_score=0.2,
                validation_required="Collect additional logs and distributed traces.",
            )
        )
        return StructuredAnalysisOutput(
            summary=f"Insufficient evidence to determine a probable root cause for {service_name}.",
            observed_symptoms=symptoms,
            findings=findings,
            root_causes=root_causes,
            contributing_factors=["Sparse telemetry in incident time window"],
            recommended_diagnostic_steps=[
                "Verify telemetry ingestion is active for the affected service.",
                "Inspect recent deployments and service health endpoints.",
            ],
            uncertainty_notes="Telemetry volume was insufficient for high-confidence RCA.",
        )

    # Evidence-grounded hypothesis generation
    if failing_dependencies:
        target = failing_dependencies[0]
        supporting = (trace_ids[:3] + log_ids[:3] + anom_ids[:2])[:6]
        root_causes.append(
            CandidateRootCauseOutput(
                hypothesis=(
                    f"Downstream dependency failure in '{target}' propagating errors to "
                    f"'{service_name}'."
                ),
                affected_component=target,
                supporting_evidence_ids=supporting,
                reasoning_summary=(
                    f"Distributed trace parent-child spans show ERROR status in '{target}' "
                    f"correlating with {signal_name} degradation on '{service_name}'."
                ),
                confidence_category="HIGH" if log_ids and trace_ids else "MEDIUM",
                confidence_score=0.88 if (log_ids and trace_ids) else 0.72,
                validation_required=f"Check health and error logs of '{target}'.",
            )
        )
        factors.append(f"Error propagation from downstream service '{target}'")
        rec_steps.append(f"Inspect '{target}' availability, logs, and circuit-breaker state.")

    if signal_name == "database_connection_count" or any(
        "connection" in str(e.attributes.get("message", "")).lower() for e in items
    ):
        supporting = (log_ids[:3] + metric_ids[:2] + anom_ids[:2])[:6]
        root_causes.append(
            CandidateRootCauseOutput(
                hypothesis=(
                    "Database connection pool saturation causing acquisition timeouts "
                    f"on '{service_name}'."
                ),
                affected_component="database-service",
                supporting_evidence_ids=supporting,
                reasoning_summary=(
                    "Elevated database_connection_count combined with connection timeout logs."
                ),
                confidence_category="HIGH" if log_ids else "MEDIUM",
                confidence_score=0.86 if log_ids else 0.7,
                validation_required="Inspect active DB connections, pool size, and slow queries.",
            )
        )
        factors.append("Database connection pool near capacity")
        rec_steps.append("Check database pool configuration and long-running transactions.")

    if signal_name == "memory_usage_bytes":
        supporting = (metric_ids[:3] + log_ids[:2] + anom_ids[:2])[:6]
        root_causes.append(
            CandidateRootCauseOutput(
                hypothesis=f"Elevated heap/memory consumption on '{service_name}'.",
                affected_component=service_name,
                supporting_evidence_ids=supporting,
                reasoning_summary="Sustained memory_usage_bytes increase with memory warnings.",
                confidence_category="HIGH" if log_ids else "MEDIUM",
                confidence_score=0.84 if log_ids else 0.68,
                validation_required=(
                    "Capture heap profile and check recent memory-intensive changes."
                ),
            )
        )
        rec_steps.append(f"Inspect memory profile and restart/scale '{service_name}' if needed.")

    if not root_causes:
        supporting = (anom_ids[:2] + metric_ids[:2] + log_ids[:2] + trace_ids[:2])[:6]
        has_multi_signal = len(supporting) >= 3 and (bool(log_ids) or bool(trace_ids))
        root_causes.append(
            CandidateRootCauseOutput(
                hypothesis=(
                    f"Performance or error degradation on '{service_name}' ({signal_name})."
                ),
                affected_component=service_name,
                supporting_evidence_ids=supporting,
                reasoning_summary=(
                    f"Correlated anomaly on {signal_name} with supporting telemetry signals."
                ),
                confidence_category="MEDIUM" if has_multi_signal else "LOW",
                confidence_score=0.72 if has_multi_signal else 0.48,
                validation_required="Review service logs, recent deploys, and downstream latency.",
            )
        )

    if doc_ids:
        findings.append(
            StructuredFindingOutput(
                category="STRONG_HYPOTHESIS",
                title="Relevant runbook documentation matched",
                description=f"Retrieved {len(doc_ids)} relevant documentation chunk(s).",
                supporting_evidence_ids=doc_ids[:3],
                confidence=0.8,
            )
        )
    if hist_ids:
        findings.append(
            StructuredFindingOutput(
                category="STRONG_HYPOTHESIS",
                title="Similar historical incidents found",
                description=(
                    f"Matched {len(hist_ids)} prior resolved incident(s) on {service_name}."
                ),
                supporting_evidence_ids=hist_ids[:3],
                confidence=0.75,
            )
        )

    if not rec_steps:
        rec_steps = [
            f"Inspect recent logs and trace spans for '{service_name}'.",
            "Verify downstream dependencies and resource utilization.",
        ]

    top = root_causes[0]
    return StructuredAnalysisOutput(
        summary=(
            f"Investigated '{incident_title}' on {service_name}. "
            f"Top candidate ({top.confidence_category}): {top.hypothesis}"
        ),
        observed_symptoms=symptoms,
        findings=findings,
        root_causes=root_causes,
        contributing_factors=factors or [f"Signal deviation on {signal_name}"],
        recommended_diagnostic_steps=rec_steps,
        uncertainty_notes=(
            "Generated via deterministic evidence correlation (no external LLM required)."
        ),
    )


def validate_and_ground_analysis(
    analysis: StructuredAnalysisOutput, collector: EvidenceCollector
) -> StructuredAnalysisOutput:
    """Ensure every finding and root cause cites only real, verified evidence IDs."""
    valid_ids = collector.valid_ids

    grounded_findings: list[StructuredFindingOutput] = []
    for f in analysis.findings:
        sup = filter_valid_evidence_ids(valid_ids, f.supporting_evidence_ids)
        con = filter_valid_evidence_ids(valid_ids, f.contradicting_evidence_ids)
        grounded_findings.append(
            f.model_copy(
                update={
                    "supporting_evidence_ids": sup,
                    "contradicting_evidence_ids": con,
                }
            )
        )

    grounded_rcs: list[CandidateRootCauseOutput] = []
    for rc in analysis.root_causes:
        sup = filter_valid_evidence_ids(valid_ids, rc.supporting_evidence_ids)
        con = filter_valid_evidence_ids(valid_ids, rc.contradicting_evidence_ids)
        # Never allow an ungrounded LLM hypothesis to claim HIGH/MEDIUM confidence
        if not sup:
            grounded_rcs.append(
                rc.model_copy(
                    update={
                        "supporting_evidence_ids": [],
                        "contradicting_evidence_ids": con,
                        "confidence_category": "INSUFFICIENT_EVIDENCE",
                        "confidence_score": 0.0,
                    }
                )
            )
        else:
            grounded_rcs.append(
                rc.model_copy(
                    update={
                        "supporting_evidence_ids": sup,
                        "contradicting_evidence_ids": con,
                    }
                )
            )

    grounded_rcs.sort(key=lambda r: r.confidence_score, reverse=True)
    return analysis.model_copy(
        update={"findings": grounded_findings, "root_causes": grounded_rcs}
    )
