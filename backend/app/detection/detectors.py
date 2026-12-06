"""Modular statistical and threshold anomaly detectors."""

import math
import statistics
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol


@dataclass(frozen=True)
class MetricSample:
    """Single time-ordered metric observation for detector evaluation."""

    id: str
    timestamp: datetime
    value: float


@dataclass(frozen=True)
class DetectorConfig:
    """Normalized detector rule configuration."""

    detector_type: str
    metric_name: str
    warning_threshold: float | None = None
    critical_threshold: float | None = None
    z_score_threshold: float = 3.0
    mad_threshold: float = 3.5
    ewma_alpha: float = 0.3
    ewma_sigma_limit: float = 3.0
    window_size: int = 30
    min_samples: int = 10


@dataclass(frozen=True)
class DetectionSignal:
    """Normalized output emitted when a detector flags an anomaly."""

    detector_type: str
    observed_value: float
    expected_value: float
    deviation_magnitude: float
    severity: str
    confidence: float | None
    confidence_rationale: str
    detected_at: datetime
    evidence_sample_ids: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


class AnomalyDetector(Protocol):
    """Common interface for all anomaly detection strategies."""

    detector_type: str

    def evaluate(
        self, series: list[MetricSample], config: DetectorConfig
    ) -> DetectionSignal | None: ...


def _classify_ratio_severity(score: float, threshold: float) -> str:
    """Deterministic severity classification from normalized deviation ratio."""
    ratio = score / max(threshold, 1e-9)
    if ratio >= 2.0:
        return "CRITICAL"
    if ratio >= 1.5:
        return "HIGH"
    if ratio >= 1.0:
        return "MEDIUM"
    return "LOW"


def _statistical_confidence(score: float, threshold: float) -> float:
    """Deterministic confidence in [0.5, 0.99] based on excess above threshold."""
    excess = max(0.0, score - threshold)
    return round(min(0.99, 0.5 + 0.49 * (1.0 - math.exp(-0.5 * excess))), 3)


class StaticThresholdDetector:
    """Detects breaches of configured warning and critical static thresholds."""

    detector_type = "static_threshold"

    def evaluate(
        self, series: list[MetricSample], config: DetectorConfig
    ) -> DetectionSignal | None:
        if not series:
            return None
        latest = series[-1]
        val = latest.value

        if config.critical_threshold is not None and val >= config.critical_threshold:
            baseline = config.warning_threshold or config.critical_threshold
            return DetectionSignal(
                detector_type=self.detector_type,
                observed_value=val,
                expected_value=baseline,
                deviation_magnitude=round(val - baseline, 4),
                severity="CRITICAL",
                confidence=1.0,
                confidence_rationale=(
                    f"Deterministic breach of critical threshold ({config.critical_threshold})"
                ),
                detected_at=latest.timestamp,
                evidence_sample_ids=[latest.id],
                metadata={"critical_threshold": config.critical_threshold},
            )

        if config.warning_threshold is not None and val >= config.warning_threshold:
            ratio = val / max(config.warning_threshold, 1e-9)
            severity = "HIGH" if ratio >= 1.25 else "MEDIUM"
            return DetectionSignal(
                detector_type=self.detector_type,
                observed_value=val,
                expected_value=config.warning_threshold,
                deviation_magnitude=round(val - config.warning_threshold, 4),
                severity=severity,
                confidence=1.0,
                confidence_rationale=(
                    f"Deterministic breach of warning threshold ({config.warning_threshold})"
                ),
                detected_at=latest.timestamp,
                evidence_sample_ids=[latest.id],
                metadata={"warning_threshold": config.warning_threshold},
            )

        return None


class RollingZScoreDetector:
    """Rolling mean and standard deviation Z-score detector."""

    detector_type = "rolling_zscore"

    def evaluate(
        self, series: list[MetricSample], config: DetectorConfig
    ) -> DetectionSignal | None:
        if len(series) < config.min_samples + 1:
            return None

        baseline = series[-(config.window_size + 1) : -1]
        values = [s.value for s in baseline]
        mean = statistics.fmean(values)
        stdev = statistics.pstdev(values)
        latest = series[-1]

        if stdev < 1e-9:
            return None

        z_score = abs(latest.value - mean) / stdev
        if z_score < config.z_score_threshold:
            return None

        return DetectionSignal(
            detector_type=self.detector_type,
            observed_value=latest.value,
            expected_value=round(mean, 4),
            deviation_magnitude=round(z_score, 4),
            severity=_classify_ratio_severity(z_score, config.z_score_threshold),
            confidence=_statistical_confidence(z_score, config.z_score_threshold),
            confidence_rationale=(
                f"Z-score {z_score:.2f} exceeds threshold {config.z_score_threshold:.2f} "
                f"over {len(values)} baseline samples"
            ),
            detected_at=latest.timestamp,
            evidence_sample_ids=[latest.id],
            metadata={
                "z_score": round(z_score, 4),
                "baseline_mean": round(mean, 4),
                "baseline_stdev": round(stdev, 4),
                "window_samples": len(values),
            },
        )


class EWMADetector:
    """Exponentially Weighted Moving Average detector for sustained shifts."""

    detector_type = "ewma"

    def evaluate(
        self, series: list[MetricSample], config: DetectorConfig
    ) -> DetectionSignal | None:
        if len(series) < config.min_samples + 1:
            return None

        baseline = series[-(config.window_size + 1) : -1]
        alpha = config.ewma_alpha
        ewma = baseline[0].value
        residuals: list[float] = []

        for sample in baseline[1:]:
            residuals.append(sample.value - ewma)
            ewma = alpha * sample.value + (1.0 - alpha) * ewma

        if len(residuals) < 2:
            return None

        res_std = statistics.pstdev(residuals)
        if res_std < 1e-9:
            return None

        latest = series[-1]
        sigma_dev = abs(latest.value - ewma) / res_std
        if sigma_dev < config.ewma_sigma_limit:
            return None

        return DetectionSignal(
            detector_type=self.detector_type,
            observed_value=latest.value,
            expected_value=round(ewma, 4),
            deviation_magnitude=round(sigma_dev, 4),
            severity=_classify_ratio_severity(sigma_dev, config.ewma_sigma_limit),
            confidence=_statistical_confidence(sigma_dev, config.ewma_sigma_limit),
            confidence_rationale=(
                f"EWMA deviation {sigma_dev:.2f}σ exceeds limit {config.ewma_sigma_limit:.2f}σ"
            ),
            detected_at=latest.timestamp,
            evidence_sample_ids=[latest.id],
            metadata={
                "ewma_expected": round(ewma, 4),
                "ewma_sigma": round(sigma_dev, 4),
                "residual_std": round(res_std, 4),
                "alpha": alpha,
            },
        )


class MADDetector:
    """Median Absolute Deviation detector robust against historical outliers."""

    detector_type = "mad"

    def evaluate(
        self, series: list[MetricSample], config: DetectorConfig
    ) -> DetectionSignal | None:
        if len(series) < config.min_samples + 1:
            return None

        baseline = series[-(config.window_size + 1) : -1]
        values = [s.value for s in baseline]
        med = statistics.median(values)
        abs_devs = [abs(v - med) for v in values]
        mad = statistics.median(abs_devs)
        latest = series[-1]

        if mad < 1e-9:
            return None

        modified_z = 0.6745 * abs(latest.value - med) / mad
        if modified_z < config.mad_threshold:
            return None

        return DetectionSignal(
            detector_type=self.detector_type,
            observed_value=latest.value,
            expected_value=round(med, 4),
            deviation_magnitude=round(modified_z, 4),
            severity=_classify_ratio_severity(modified_z, config.mad_threshold),
            confidence=_statistical_confidence(modified_z, config.mad_threshold),
            confidence_rationale=(
                f"Modified Z-score {modified_z:.2f} exceeds MAD threshold "
                f"{config.mad_threshold:.2f}"
            ),
            detected_at=latest.timestamp,
            evidence_sample_ids=[latest.id],
            metadata={
                "modified_z": round(modified_z, 4),
                "median": round(med, 4),
                "mad": round(mad, 4),
                "window_samples": len(values),
            },
        )


DETECTOR_REGISTRY: dict[str, AnomalyDetector] = {
    "static_threshold": StaticThresholdDetector(),
    "rolling_zscore": RollingZScoreDetector(),
    "ewma": EWMADetector(),
    "mad": MADDetector(),
}
