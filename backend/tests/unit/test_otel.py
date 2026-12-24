"""Unit tests for OpenTelemetry span context and structured log correlation."""

from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider

from app.core.logging import _otel_context_processor
from app.core.otel import _EXCLUDED_URLS, get_current_trace_context


def test_otel_excludes_otlp_ingestion_to_prevent_loops() -> None:
    for path in ("health", "metrics", "v1/logs", "v1/metrics", "v1/traces"):
        assert path in _EXCLUDED_URLS


def test_self_observability_prometheus_metrics_registered() -> None:
    from prometheus_client import generate_latest

    from app.otlp import metrics as _m  # noqa: F401

    text = generate_latest().decode("utf-8")
    for metric_name in (
        "tracepilot_http_requests_total",
        "tracepilot_http_request_duration_seconds",
        "tracepilot_db_pool_checked_out",
        "tracepilot_redis_available",
        "tracepilot_investigation_failures_total",
        "tracepilot_remediation_failures_total",
    ):
        assert metric_name in text


def test_otel_trace_context_and_log_correlation() -> None:
    provider = TracerProvider()
    tracer = provider.get_tracer("tracepilot.test")

    with tracer.start_as_current_span("test-operation"):
        ctx = get_current_trace_context()
        assert "trace_id" in ctx
        assert "span_id" in ctx
        assert len(ctx["trace_id"]) == 32
        assert len(ctx["span_id"]) == 16

        event: dict[str, object] = {"event": "unit_test"}
        enriched = _otel_context_processor(None, "info", event)
        assert enriched["trace_id"] == ctx["trace_id"]
        assert enriched["span_id"] == ctx["span_id"]

    # Outside any active span
    assert trace.get_current_span().get_span_context().is_valid is False
