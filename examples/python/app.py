"""TracePilot Python OpenTelemetry SDK integration example (Traces, Metrics, Logs)."""

import os

from opentelemetry import logs, metrics, trace
from opentelemetry.exporter.otlp.proto.http.log_exporter import OTLPLogExporter
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.logs import SeverityNumber
from opentelemetry.sdk.logs import LoggerProvider
from opentelemetry.sdk.logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import SERVICE_NAME, Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

ENDPOINT = os.environ.get("TRACEPILOT_ENDPOINT", "http://localhost:8000").rstrip("/")
INGEST_KEY = os.environ["TRACEPILOT_INGEST_KEY"]
HEADERS = {"Authorization": f"Bearer {INGEST_KEY}"}

resource = Resource.create(
    {
        SERVICE_NAME: os.environ.get("OTEL_SERVICE_NAME", "checkout-python"),
        "deployment.environment": os.environ.get("OTEL_ENVIRONMENT", "production"),
    }
)

# 1. Traces
tracer_provider = TracerProvider(resource=resource)
tracer_provider.add_span_processor(
    BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{ENDPOINT}/v1/traces", headers=HEADERS))
)
trace.set_tracer_provider(tracer_provider)

# 2. Metrics
metric_reader = PeriodicExportingMetricReader(
    OTLPMetricExporter(endpoint=f"{ENDPOINT}/v1/metrics", headers=HEADERS),
    export_interval_millis=5000,
)
meter_provider = MeterProvider(resource=resource, metric_readers=[metric_reader])
metrics.set_meter_provider(meter_provider)

# 3. Logs
logger_provider = LoggerProvider(resource=resource)
logger_provider.add_log_record_processor(
    BatchLogRecordProcessor(OTLPLogExporter(endpoint=f"{ENDPOINT}/v1/logs", headers=HEADERS))
)
logs.set_logger_provider(logger_provider)


def main() -> None:
    tracer = trace.get_tracer(__name__)
    meter = metrics.get_meter(__name__)
    otel_logger = logs.get_logger(__name__)
    req_counter = meter.create_counter("http_requests_total", unit="1")

    with tracer.start_as_current_span("process_checkout"):
        req_counter.add(1, {"route": "/checkout", "status": "200"})
        otel_logger.emit(
            body="Checkout completed successfully",
            severity_text="INFO",
            severity_number=SeverityNumber.INFO,
            attributes={"route": "/checkout"},
        )

    # Graceful shutdown flushes all telemetry batches
    tracer_provider.shutdown()
    meter_provider.shutdown()
    logger_provider.shutdown()


if __name__ == "__main__":
    main()
