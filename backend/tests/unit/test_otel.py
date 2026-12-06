"""Unit tests for OpenTelemetry span context and structured log correlation."""

from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider

from app.core.logging import _otel_context_processor
from app.core.otel import get_current_trace_context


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
