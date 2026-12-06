"""Domain exceptions for telemetry ingestion and querying."""


class TelemetryError(Exception):
    """Base exception for telemetry operations."""


class PayloadTooLargeError(TelemetryError):
    """Raised when an incoming telemetry payload exceeds configured byte limits."""


class BatchLimitExceededError(TelemetryError):
    """Raised when an ingestion batch exceeds MAX_INGEST_BATCH_SIZE."""


class InvalidTimeRangeError(TelemetryError):
    """Raised when query start_time is after end_time or window is invalid."""
