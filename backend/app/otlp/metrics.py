"""Internal Prometheus observability metrics for OTLP ingestion and scheduler health."""

from prometheus_client import Counter, Histogram

OTLP_REQUESTS_TOTAL = Counter(
    "tracepilot_otlp_requests_total",
    "Total OTLP HTTP requests handled by signal, protocol, and HTTP status",
    labelnames=("signal", "protocol", "status"),
)

OTLP_EVENTS_TOTAL = Counter(
    "tracepilot_otlp_events_total",
    "Total OTLP telemetry events processed by signal and outcome",
    labelnames=("signal", "outcome"),
)

OTLP_INGESTION_DURATION_SECONDS = Histogram(
    "tracepilot_otlp_ingestion_duration_seconds",
    "End-to-end OTLP request processing latency in seconds",
    labelnames=("signal",),
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
)

OTLP_AUTH_FAILURES_TOTAL = Counter(
    "tracepilot_otlp_auth_failures_total",
    "Total OTLP authentication and transport security rejections",
    labelnames=("reason",),
)

OTLP_RATE_LIMITED_TOTAL = Counter(
    "tracepilot_otlp_rate_limited_total",
    "Total OTLP requests rejected due to rate limiting",
)

OTLP_QUOTA_EXCEEDED_TOTAL = Counter(
    "tracepilot_otlp_quota_exceeded_total",
    "Total OTLP requests rejected due to daily organization quota",
)

OTLP_REDIS_ERRORS_TOTAL = Counter(
    "tracepilot_otlp_redis_errors_total",
    "Total Redis backend errors encountered by the OTLP limiter",
)

OTLP_DB_ERRORS_TOTAL = Counter(
    "tracepilot_otlp_db_errors_total",
    "Total database persistence errors during OTLP ingestion",
    labelnames=("signal",),
)

DETECTION_CYCLES_TOTAL = Counter(
    "tracepilot_detection_cycles_total",
    "Total background anomaly detection cycles by outcome",
    labelnames=("status",),
)
