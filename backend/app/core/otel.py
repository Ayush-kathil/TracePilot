"""OpenTelemetry SDK setup, FastAPI instrumentation, and trace-log correlation."""

from fastapi import FastAPI
from opentelemetry import trace
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.resources import SERVICE_NAME, Resource
from opentelemetry.sdk.trace import TracerProvider

from app.core.config import get_settings

_configured = False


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
        trace.set_tracer_provider(provider)
        _configured = True

    FastAPIInstrumentor.instrument_app(app, excluded_urls="health,metrics")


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
