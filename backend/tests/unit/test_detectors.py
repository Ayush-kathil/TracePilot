"""Unit tests for statistical and threshold anomaly detectors."""

from datetime import UTC, datetime, timedelta

from app.detection.detectors import (
    DetectorConfig,
    EWMADetector,
    MADDetector,
    MetricSample,
    RollingZScoreDetector,
    StaticThresholdDetector,
)


def _make_series(values: list[float]) -> list[MetricSample]:
    base = datetime(2026, 12, 6, 12, 0, 0, tzinfo=UTC)
    return [
        MetricSample(id=f"s-{i}", timestamp=base + timedelta(seconds=i * 10), value=v)
        for i, v in enumerate(values)
    ]


def test_static_threshold_detector() -> None:
    det = StaticThresholdDetector()
    cfg = DetectorConfig(
        detector_type="static_threshold",
        metric_name="http_request_duration_ms",
        warning_threshold=250.0,
        critical_threshold=600.0,
    )
    assert det.evaluate(_make_series([100.0]), cfg) is None

    warn_sig = det.evaluate(_make_series([100.0, 280.0]), cfg)
    assert warn_sig is not None
    assert warn_sig.severity == "MEDIUM"
    assert warn_sig.confidence == 1.0

    crit_sig = det.evaluate(_make_series([100.0, 750.0]), cfg)
    assert crit_sig is not None
    assert crit_sig.severity == "CRITICAL"


def test_rolling_zscore_detector_and_edge_cases() -> None:
    det = RollingZScoreDetector()
    cfg = DetectorConfig(
        detector_type="rolling_zscore",
        metric_name="http_request_duration_ms",
        z_score_threshold=3.0,
        min_samples=10,
    )
    # Insufficient samples
    assert det.evaluate(_make_series([30.0] * 5 + [500.0]), cfg) is None

    # Zero-variance baseline handled safely
    assert det.evaluate(_make_series([30.0] * 15 + [500.0]), cfg) is None

    # Realistic noisy baseline + spike
    baseline = [30.0 + (i % 5) for i in range(20)]
    assert det.evaluate(_make_series(baseline + [32.0]), cfg) is None

    spike = det.evaluate(_make_series(baseline + [180.0]), cfg)
    assert spike is not None
    assert spike.severity in {"HIGH", "CRITICAL"}
    assert spike.confidence is not None and 0.5 <= spike.confidence <= 0.99


def test_ewma_detector() -> None:
    det = EWMADetector()
    cfg = DetectorConfig(
        detector_type="ewma",
        metric_name="cpu_usage_percent",
        ewma_alpha=0.3,
        ewma_sigma_limit=3.0,
        min_samples=10,
    )
    baseline = [25.0 + (i % 4) for i in range(20)]
    assert det.evaluate(_make_series(baseline + [27.0]), cfg) is None

    shift = det.evaluate(_make_series(baseline + [92.0]), cfg)
    assert shift is not None
    assert shift.detector_type == "ewma"
    assert shift.deviation_magnitude >= 3.0


def test_mad_detector_robust_to_historical_outlier() -> None:
    det = MADDetector()
    cfg = DetectorConfig(
        detector_type="mad",
        metric_name="http_request_duration_ms",
        mad_threshold=3.5,
        min_samples=10,
    )
    # Baseline has one historical outlier (999.0) that should not mask a new spike
    baseline = [30.0 + (i % 5) for i in range(19)] + [999.0]
    spike = det.evaluate(_make_series(baseline + [150.0]), cfg)
    assert spike is not None
    assert spike.detector_type == "mad"
    assert spike.severity in {"HIGH", "CRITICAL"}

    # Zero MAD handled safely
    assert det.evaluate(_make_series([30.0] * 15 + [150.0]), cfg) is None
