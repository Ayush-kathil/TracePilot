"""Bounded LangGraph investigation orchestrator with deterministic fallback."""

import asyncio
import time
from datetime import UTC, datetime, timedelta
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.logging import get_logger
from app.investigation.evidence import EvidenceCollector
from app.investigation.models import (
    Investigation,
    InvestigationFinding,
    InvestigationRootCause,
    InvestigationStep,
)
from app.investigation.providers.base import (
    LLMProvider,
    ProviderUnavailableError,
    get_configured_llm_provider,
)
from app.investigation.providers.prompts import build_analysis_prompt
from app.investigation.providers.schemas import StructuredAnalysisOutput
from app.investigation.rca import build_deterministic_analysis, validate_and_ground_analysis
from app.investigation.retrieval.service import search_knowledge_base
from app.investigation.tools.telemetry_tools import (
    analyze_dependencies_tool,
    analyze_metrics_tool,
    analyze_traces_tool,
    load_incident_context_tool,
    search_historical_incidents_tool,
    search_logs_tool,
)

logger = get_logger(__name__)


class InvestigationGraphState(TypedDict, total=False):
    """Explicit bounded state passed through the LangGraph investigation workflow."""

    incident_id: str
    incident_title: str
    service_name: str
    signal_name: str
    severity: str
    start_time: datetime
    end_time: datetime
    trace_ids: list[str]
    affected_services: list[str]
    failing_dependencies: list[str]
    metric_stats: dict[str, Any]
    step_logs: list[dict[str, Any]]
    tool_calls: int
    llm_calls: int
    provider_error: str
    final_status: str
    mode: str
    provider_name: str
    model_name: str
    analysis: StructuredAnalysisOutput


async def run_investigation_workflow(
    db: AsyncSession,
    investigation: Investigation,
    *,
    lookback_minutes: int = 60,
    llm_provider_override: LLMProvider | None = None,
) -> Investigation:
    """Execute the bounded LangGraph investigation workflow and persist results."""
    settings = get_settings()
    t0 = time.perf_counter()
    investigation.status = "RUNNING"
    investigation.started_at = datetime.now(UTC)
    await db.flush()

    collector = EvidenceCollector(max_items=60)
    provider = llm_provider_override or get_configured_llm_provider()

    async def node_load_context(state: InvestigationGraphState) -> InvestigationGraphState:
        st_t0 = time.perf_counter()
        ctx = await load_incident_context_tool(db, state["incident_id"])
        if ctx is None:
            raise ValueError(f"Incident '{state['incident_id']}' not found")
        inc = ctx["incident"]
        anomalies = ctx["anomalies"]

        collector.add(
            evidence_type="INCIDENT",
            source_record_id=inc.id,
            service_name=inc.service_name,
            timestamp=inc.first_detected_at,
            attributes={"title": inc.title, "severity": inc.severity, "status": inc.status},
            relevance_explanation="Primary incident under investigation",
            retrieval_method="load_incident_context_tool",
            relevance_score=1.0,
        )
        for anom in anomalies[:10]:
            collector.add(
                evidence_type="ANOMALY",
                source_record_id=anom.id,
                service_name=anom.service_name,
                timestamp=anom.detected_at,
                attributes={
                    "metric_name": anom.metric_name,
                    "detector_type": anom.detector_type,
                    "observed": anom.observed_value,
                    "expected": anom.expected_value,
                    "severity": anom.severity,
                },
                relevance_explanation=anom.confidence_rationale or "Linked anomaly",
                retrieval_method="load_incident_context_tool",
                relevance_score=0.95,
            )

        end_t = datetime.now(UTC)
        base_t = inc.first_detected_at
        if base_t.tzinfo is None:
            base_t = base_t.replace(tzinfo=UTC)
        start_t = min(base_t - timedelta(minutes=15), end_t - timedelta(minutes=lookback_minutes))

        steps = list(state.get("step_logs", []))
        steps.append(
            {
                "step_name": "load_incident_context",
                "status": "completed",
                "summary": f"Loaded incident and {len(anomalies)} linked anomalies",
                "tool_calls": 1,
                "duration_ms": round((time.perf_counter() - st_t0) * 1000.0, 2),
            }
        )
        return {
            "incident_title": inc.title,
            "service_name": inc.service_name,
            "signal_name": inc.signal_name or "unknown",
            "severity": inc.severity,
            "start_time": start_t,
            "end_time": end_t,
            "affected_services": [inc.service_name],
            "step_logs": steps,
            "tool_calls": state.get("tool_calls", 0) + 1,
        }

    async def node_collect_logs(state: InvestigationGraphState) -> InvestigationGraphState:
        st_t0 = time.perf_counter()
        logs = await search_logs_tool(
            db,
            service_name=state["service_name"],
            start_time=state["start_time"],
            end_time=state["end_time"],
            limit=20,
        )
        for log in logs:
            collector.add(
                evidence_type="LOG",
                source_record_id=log.id,
                service_name=log.service_name,
                timestamp=log.timestamp,
                attributes={"level": log.level, "message": log.message, "trace_id": log.trace_id},
                relevance_explanation=f"{log.level} log during incident window",
                retrieval_method="search_logs_tool",
                relevance_score=0.88 if log.level in {"ERROR", "CRITICAL"} else 0.7,
            )
        steps = list(state.get("step_logs", []))
        steps.append(
            {
                "step_name": "analyze_logs",
                "status": "completed",
                "summary": f"Collected {len(logs)} WARNING/ERROR/CRITICAL logs",
                "tool_calls": 1,
                "duration_ms": round((time.perf_counter() - st_t0) * 1000.0, 2),
            }
        )
        return {"step_logs": steps, "tool_calls": state.get("tool_calls", 0) + 1}

    async def node_collect_metrics(state: InvestigationGraphState) -> InvestigationGraphState:
        st_t0 = time.perf_counter()
        stats = await analyze_metrics_tool(
            db,
            service_name=state["service_name"],
            metric_name=state["signal_name"],
            start_time=state["start_time"],
            end_time=state["end_time"],
            limit=60,
        )
        pts = stats.get("points", [])
        if pts:
            latest = pts[-1]
            collector.add(
                evidence_type="METRIC",
                source_record_id=latest.id,
                service_name=latest.service_name,
                timestamp=latest.timestamp,
                attributes={
                    "metric_name": latest.metric_name,
                    "latest": stats.get("latest"),
                    "mean": stats.get("mean"),
                    "max": stats.get("max"),
                    "pct_change": stats.get("pct_change"),
                },
                relevance_explanation="Metric window statistics for incident signal",
                retrieval_method="analyze_metrics_tool",
                relevance_score=0.85,
            )
        clean_stats = {k: v for k, v in stats.items() if k != "points"}
        steps = list(state.get("step_logs", []))
        steps.append(
            {
                "step_name": "analyze_metrics",
                "status": "completed",
                "summary": f"Analyzed {stats.get('count', 0)} metric samples",
                "tool_calls": 1,
                "duration_ms": round((time.perf_counter() - st_t0) * 1000.0, 2),
            }
        )
        return {
            "metric_stats": clean_stats,
            "step_logs": steps,
            "tool_calls": state.get("tool_calls", 0) + 1,
        }

    async def node_collect_traces(state: InvestigationGraphState) -> InvestigationGraphState:
        st_t0 = time.perf_counter()
        trace_info = await analyze_traces_tool(
            db,
            service_name=state["service_name"],
            start_time=state["start_time"],
            end_time=state["end_time"],
            limit=30,
        )
        for sp in (trace_info["error_spans"] + trace_info["slow_spans"])[:10]:
            collector.add(
                evidence_type="TRACE",
                source_record_id=sp.id,
                service_name=sp.service_name,
                timestamp=sp.start_time,
                attributes={
                    "trace_id": sp.trace_id,
                    "operation": sp.operation_name,
                    "duration_ms": sp.duration_ms,
                    "status": sp.status,
                },
                relevance_explanation=f"Trace span ({sp.status}, {sp.duration_ms}ms)",
                retrieval_method="analyze_traces_tool",
                relevance_score=0.9 if sp.status == "ERROR" else 0.75,
            )

        deps = await analyze_dependencies_tool(
            db,
            service_name=state["service_name"],
            trace_ids=trace_info["trace_ids"],
        )
        affected = sorted(
            set(state.get("affected_services", [])) | set(deps["failing_dependencies"])
        )
        steps = list(state.get("step_logs", []))
        steps.append(
            {
                "step_name": "analyze_traces_and_dependencies",
                "status": "completed",
                "summary": (
                    f"Inspected {trace_info['total_spans']} spans; "
                    f"failing_deps={deps['failing_dependencies']}"
                ),
                "tool_calls": 2,
                "duration_ms": round((time.perf_counter() - st_t0) * 1000.0, 2),
            }
        )
        return {
            "trace_ids": trace_info["trace_ids"],
            "affected_services": affected,
            "failing_dependencies": deps["failing_dependencies"],
            "step_logs": steps,
            "tool_calls": state.get("tool_calls", 0) + 2,
        }

    async def node_collect_history_and_docs(
        state: InvestigationGraphState,
    ) -> InvestigationGraphState:
        st_t0 = time.perf_counter()
        hist = await search_historical_incidents_tool(
            db,
            service_name=state["service_name"],
            signal_name=state["signal_name"],
            exclude_incident_id=state["incident_id"],
            limit=5,
        )
        for h in hist:
            collector.add(
                evidence_type="HISTORICAL_FINDING",
                source_record_id=h.id,
                service_name=h.service_name,
                timestamp=h.resolved_at or h.updated_at,
                attributes={"title": h.title, "resolution_summary": h.resolution_summary},
                relevance_explanation="Historical resolved incident on same service",
                retrieval_method="search_historical_incidents_tool",
                relevance_score=0.72,
            )

        query_text = f"{state['service_name']} {state['signal_name']} {state['incident_title']}"
        hits = await search_knowledge_base(
            db, query=query_text, service_name=state["service_name"], top_k=3, min_score=0.1
        )
        for hit in hits:
            collector.add(
                evidence_type="DOCUMENTATION",
                source_record_id=hit.chunk_id,
                service_name=hit.service_name,
                timestamp=datetime.now(UTC),
                attributes={
                    "document_title": hit.document_title,
                    "filename": hit.filename,
                    "score": hit.score,
                    "excerpt": hit.content[:300],
                },
                relevance_explanation=f"RAG match ({hit.score:.2f}) in {hit.filename}",
                retrieval_method="search_knowledge_base",
                relevance_score=min(0.95, 0.5 + hit.score * 0.5),
            )

        steps = list(state.get("step_logs", []))
        steps.append(
            {
                "step_name": "retrieve_history_and_docs",
                "status": "completed",
                "summary": (
                    f"Matched {len(hist)} historical incident(s) and {len(hits)} doc chunk(s)"
                ),
                "tool_calls": 2,
                "duration_ms": round((time.perf_counter() - st_t0) * 1000.0, 2),
            }
        )
        return {"step_logs": steps, "tool_calls": state.get("tool_calls", 0) + 2}

    async def node_synthesize(state: InvestigationGraphState) -> InvestigationGraphState:
        st_t0 = time.perf_counter()
        det_analysis = build_deterministic_analysis(
            incident_title=state["incident_title"],
            service_name=state["service_name"],
            signal_name=state["signal_name"],
            collector=collector,
            failing_dependencies=state.get("failing_dependencies", []),
            metric_stats=state.get("metric_stats", {}),
        )

        final_analysis = det_analysis
        final_status = "COMPLETED"
        mode = "deterministic"
        provider_name = "deterministic"
        model_name = "rule-engine-v1"
        provider_error = ""
        llm_calls = state.get("llm_calls", 0)

        if provider is not None and llm_calls < settings.investigation_max_llm_calls:
            prompt = build_analysis_prompt(
                incident_title=state["incident_title"],
                service_name=state["service_name"],
                signal_name=state["signal_name"],
                severity=state["severity"],
                evidence=collector.items,
            )
            try:
                llm_calls += 1
                llm_out = await provider.analyze(prompt, timeout_seconds=20.0)
                final_analysis = validate_and_ground_analysis(llm_out, collector)
                mode = provider.provider_name
                provider_name = provider.provider_name
                model_name = provider.model_name
            except ProviderUnavailableError as exc:
                provider_error = str(exc)
                final_status = "PARTIAL"
                final_analysis = det_analysis.model_copy(
                    update={
                        "uncertainty_notes": (
                            f"LLM provider unavailable ({provider_error}); "
                            "completed deterministic evidence analysis."
                        )
                    }
                )

        steps = list(state.get("step_logs", []))
        steps.append(
            {
                "step_name": "synthesize_and_validate",
                "status": "completed" if not provider_error else "partial",
                "summary": (
                    f"Synthesized findings ({mode}) with {len(collector.items)} evidence items"
                ),
                "tool_calls": 0,
                "duration_ms": round((time.perf_counter() - st_t0) * 1000.0, 2),
            }
        )
        return {
            "analysis": final_analysis,
            "final_status": final_status,
            "mode": mode,
            "provider_name": provider_name,
            "model_name": model_name,
            "provider_error": provider_error,
            "llm_calls": llm_calls,
            "step_logs": steps,
        }

    graph = StateGraph(InvestigationGraphState)
    graph.add_node("load_context", node_load_context)
    graph.add_node("collect_logs", node_collect_logs)
    graph.add_node("collect_metrics", node_collect_metrics)
    graph.add_node("collect_traces", node_collect_traces)
    graph.add_node("collect_history_and_docs", node_collect_history_and_docs)
    graph.add_node("synthesize", node_synthesize)

    graph.add_edge(START, "load_context")
    graph.add_edge("load_context", "collect_logs")
    graph.add_edge("collect_logs", "collect_metrics")
    graph.add_edge("collect_metrics", "collect_traces")
    graph.add_edge("collect_traces", "collect_history_and_docs")
    graph.add_edge("collect_history_and_docs", "synthesize")
    graph.add_edge("synthesize", END)

    compiled = graph.compile()

    try:
        result_state: dict[str, Any] = await asyncio.wait_for(
            compiled.ainvoke(
                {"incident_id": investigation.incident_id},
                config={"recursion_limit": settings.investigation_max_steps},
            ),
            timeout=float(settings.investigation_timeout_seconds),
        )
    except Exception as exc:
        from app.otlp.metrics import INVESTIGATION_FAILURES_TOTAL

        INVESTIGATION_FAILURES_TOTAL.inc()
        investigation.status = "FAILED"
        investigation.error_message = str(exc)
        investigation.completed_at = datetime.now(UTC)
        investigation.duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        await db.flush()
        logger.exception("investigation_workflow_failed", investigation_id=investigation.id)
        return investigation

    analysis = result_state["analysis"]
    await collector.persist(db, investigation.id)

    for idx, step in enumerate(result_state.get("step_logs", []), start=1):
        db.add(
            InvestigationStep(
                investigation_id=investigation.id,
                step_index=idx,
                step_name=step["step_name"],
                status=step["status"],
                summary=step["summary"],
                tool_calls=step["tool_calls"],
                duration_ms=step["duration_ms"],
            )
        )

    for rank, f in enumerate(analysis.findings, start=1):
        db.add(
            InvestigationFinding(
                investigation_id=investigation.id,
                category=f.category,
                title=f.title,
                description=f.description,
                supporting_evidence_ids=f.supporting_evidence_ids,
                contradicting_evidence_ids=f.contradicting_evidence_ids,
                confidence=f.confidence,
                rank=rank,
            )
        )

    for rank, rc in enumerate(analysis.root_causes, start=1):
        db.add(
            InvestigationRootCause(
                investigation_id=investigation.id,
                hypothesis=rc.hypothesis,
                affected_component=rc.affected_component,
                supporting_evidence_ids=rc.supporting_evidence_ids,
                contradicting_evidence_ids=rc.contradicting_evidence_ids,
                reasoning_summary=rc.reasoning_summary,
                confidence_category=rc.confidence_category,
                confidence_score=rc.confidence_score,
                validation_required=rc.validation_required,
                rank=rank,
            )
        )

    investigation.status = result_state.get("final_status", "COMPLETED")
    investigation.mode = result_state.get("mode", "deterministic")
    investigation.provider_name = result_state.get("provider_name", "deterministic")
    investigation.model_name = result_state.get("model_name", "")
    investigation.summary = analysis.summary
    investigation.observed_symptoms = analysis.observed_symptoms
    investigation.affected_services = result_state.get("affected_services", [])
    investigation.contributing_factors = analysis.contributing_factors
    investigation.recommended_steps = analysis.recommended_diagnostic_steps
    investigation.uncertainty_notes = analysis.uncertainty_notes
    investigation.error_message = result_state.get("provider_error", "")
    investigation.step_count = len(result_state.get("step_logs", []))
    investigation.tool_call_count = result_state.get("tool_calls", 0)
    investigation.llm_call_count = result_state.get("llm_calls", 0)
    investigation.completed_at = datetime.now(UTC)
    investigation.duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    await db.flush()
    return investigation
