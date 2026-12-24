"""OpenTelemetry SDK setup, FastAPI instrumentation, and trace-log correlation."""

from fastapi import FastAPI
from opentelemetry import trace
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.resources import SERVICE_NAME, Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from app.core.config import get_settings

_configured = False

# Exclude OTLP ingestion and health/metrics endpoints to prevent recursive telemetry loops
# when TracePilot exports self-observability spans to its own OTLP/Collector pipeline.
_EXCLUDED_URLS = "health,metrics,v1/logs,v1/metrics,v1/traces"


def configure_otel(app: FastAPI) -> None:
    """Initialize OpenTelemetry TracerProvider and instrument FastAPI requests."""
    global _configured
    settings = get_settings()
    if not settings.otel_enabled:
        return

    if not _configured:
        resource = Resource.create(
            {
                SERVICE_NAME: settings.app_name,
                "deployment.environment": settings.app_env,
            }
        )
        provider = TracerProvider(resource=resource)
        if settings.otel_exporter_otlp_endpoint:
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

            endpoint = settings.otel_exporter_otlp_endpoint.rstrip("/")
            if not endpoint.endswith("/v1/traces"):
                endpoint = f"{endpoint}/v1/traces"
            provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint)))
        trace.set_tracer_provider(provider)
        _configured = True

    FastAPIInstrumentor.instrument_app(app, excluded_urls=_EXCLUDED_URLS)


def get_current_trace_context() -> dict[str, str]:
    """Return active OTel trace_id and span_id as hex strings when recording."""
    span = trace.get_current_span()
    ctx = span.get_span_context()
    if not ctx or not ctx.is_valid:
        return {}
    return {
        "trace_id": format(ctx.trace_id, "032x"),
        "span_id": format(ctx.span_id, "016x"),
    }
