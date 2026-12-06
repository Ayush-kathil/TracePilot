"""Unit tests for telemetry redaction, normalization, and validation."""

from datetime import UTC, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.telemetry.normalizer import normalize_span_timing, normalize_utc
from app.telemetry.redaction import RedactionConfig, redact_mapping, redact_text
from app.telemetry.schemas import LogIngestItem, MetricIngestItem, TraceSpanIngestItem


def test_redact_text_and_nested_mapping() -> None:
    msg = (
        "DB error postgresql://admin:SuperSecret99@db.local:5432/prod "
        "with Bearer eyJhbGciOiJIUzI1NiJ9.abc.def and sk-live1234567890"
    )
    cleaned_msg, changed = redact_text(msg)
    assert changed is True
    assert "SuperSecret99" not in cleaned_msg
    assert "eyJhbGciOiJIUzI1NiJ9" not in cleaned_msg
    assert "sk-live1234567890" not in cleaned_msg
    assert "[REDACTED]" in cleaned_msg

    payload = {
        "user": "alice@example.com",
        "api_key": "secret-key-val",
        "nested": {
            "password": "my-password",
            "safe": "ok",
            "items": [{"token": "tok-123"}, "normal text"],
        },
    }
    cleaned_map, map_changed = redact_mapping(payload)
    assert map_changed is True
    assert cleaned_map["user"] == "alice@example.com"
    assert cleaned_map["api_key"] == "[REDACTED]"
    assert cleaned_map["nested"]["password"] == "[REDACTED]"
    assert cleaned_map["nested"]["safe"] == "ok"
    assert cleaned_map["nested"]["items"][0]["token"] == "[REDACTED]"
    assert cleaned_map["nested"]["items"][1] == "normal text"

    # Configurable email redaction
    email_cleaned, email_changed = redact_text(
        "Contact bob@corp.io", RedactionConfig(redact_emails=True)
    )
    assert email_changed is True
    assert "bob@corp.io" not in email_cleaned


def test_timestamp_and_span_normalization() -> None:
    ist = timezone(timedelta(hours=5, minutes=30))
    dt = datetime(2026, 12, 6, 12, 0, 0, tzinfo=ist)
    utc_dt = normalize_utc(dt)
    assert utc_dt.tzinfo == UTC
    assert utc_dt.hour == 6 and utc_dt.minute == 30

    start = datetime(2026, 12, 6, 10, 0, 0, tzinfo=UTC)
    s, e, dur = normalize_span_timing(start, None, 125.5)
    assert dur == 125.5
    assert (e - s).total_seconds() * 1000 == pytest.approx(125.5)

    with pytest.raises(ValueError):
        normalize_span_timing(start, start - timedelta(seconds=1), None)


def test_schema_validation_limits() -> None:
    with pytest.raises(ValidationError):
        MetricIngestItem(
            metric_name="cpu_usage",
            service_name="api-gateway",
            value=float("nan"),
        )

    with pytest.raises(ValidationError):
        MetricIngestItem(
            metric_name="cpu_usage",
            service_name="api-gateway",
            value=42.0,
            labels={f"k{i}": "v" for i in range(16)},
        )

    with pytest.raises(ValidationError):
        TraceSpanIngestItem(
            trace_id="abcd1234",
            span_id="span1",
            parent_span_id="span1",
            service_name="api-gateway",
            operation_name="GET /",
            start_time=datetime.now(UTC),
            duration_ms=10.0,
        )

    valid_log = LogIngestItem(
        level="ERROR",
        message="Timeout",
        service_name="payment-service",
    )
    assert valid_log.level == "ERROR"
