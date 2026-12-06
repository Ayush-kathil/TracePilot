"""Normalization helpers for timestamps, log levels, and span durations."""

from datetime import UTC, datetime, timedelta


def normalize_utc(ts: datetime | None) -> datetime:
    """Convert naive or offset datetimes to timezone-aware UTC; default to now(UTC)."""
    if ts is None:
        return datetime.now(UTC)
    if ts.tzinfo is None:
        return ts.replace(tzinfo=UTC)
    return ts.astimezone(UTC)


def normalize_span_timing(
    start_time: datetime,
    end_time: datetime | None,
    duration_ms: float | None,
) -> tuple[datetime, datetime, float]:
    """Normalize span start/end timestamps to UTC and compute non-negative duration_ms."""
    start_utc = normalize_utc(start_time)

    if end_time is not None:
        end_utc = normalize_utc(end_time)
        computed_ms = (end_utc - start_utc).total_seconds() * 1000.0
        if computed_ms < 0:
            raise ValueError("Span end_time cannot be earlier than start_time")
        final_duration = duration_ms if duration_ms is not None else round(computed_ms, 3)
        return start_utc, end_utc, round(final_duration, 3)

    if duration_ms is None or duration_ms < 0:
        raise ValueError("Span duration_ms must be non-negative when end_time is omitted")

    end_utc = start_utc + timedelta(milliseconds=duration_ms)
    return start_utc, end_utc, round(duration_ms, 3)
