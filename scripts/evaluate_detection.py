"""Reproducible detection quality evaluation on labelled synthetic datasets."""

import math
import os
import platform
import random
import sys
import time
from datetime import UTC, datetime, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from app.detection.detectors import (
    DETECTOR_REGISTRY,
    DetectorConfig,
    MetricSample,
)


def _generate_labelled_series(seed: int = 42) -> tuple[list[MetricSample], list[bool]]:
    """Generate 300 points covering noisy baseline, seasonal wave, spikes, drift, and recovery."""
    rng = random.Random(seed)  # noqa: S311
    base = datetime(2026, 12, 6, 12, 0, 0, tzinfo=UTC)
    samples: list[MetricSample] = []
    labels: list[bool] = []

    for i in range(300):
        # Seasonal-like baseline around 45 ms +/- 6 ms noise
        seasonal = 5.0 * math.sin(2.0 * math.pi * i / 40.0)
        val = 45.0 + seasonal + rng.gauss(0.0, 2.5)
        is_anomaly = False

        # Sudden spikes (indices 60..64)
        if 60 <= i <= 64:
            val = 320.0 + rng.uniform(0.0, 60.0)
            is_anomaly = True
        # Gradual increase + sustained high + recovery (indices 140..155)
        elif 140 <= i <= 155:
            val = 120.0 + (i - 140) * 18.0
            is_anomaly = True
        # Single isolated spike (index 220)
        elif i == 220:
            val = 410.0
            is_anomaly = True

        samples.append(
            MetricSample(
                id=f"eval-{i}",
                timestamp=base + timedelta(seconds=i * 10),
                value=round(max(1.0, val), 3),
            )
        )
        labels.append(is_anomaly)

    return samples, labels


def evaluate() -> None:
    """Evaluate all 4 detectors using sliding windows and print actual confusion metrics."""
    samples, labels = _generate_labelled_series(seed=42)
    configs = {
        "static_threshold": DetectorConfig(
            detector_type="static_threshold",
            metric_name="http_request_duration_ms",
            warning_threshold=110.0,
            critical_threshold=280.0,
        ),
        "rolling_zscore": DetectorConfig(
            detector_type="rolling_zscore",
            metric_name="http_request_duration_ms",
            z_score_threshold=3.0,
            window_size=30,
            min_samples=15,
        ),
        "ewma": DetectorConfig(
            detector_type="ewma",
            metric_name="http_request_duration_ms",
            ewma_alpha=0.3,
            ewma_sigma_limit=3.0,
            window_size=30,
            min_samples=15,
        ),
        "mad": DetectorConfig(
            detector_type="mad",
            metric_name="http_request_duration_ms",
            mad_threshold=3.5,
            window_size=30,
            min_samples=15,
        ),
    }

    print("=== TracePilot Detection Quality Evaluation ===")
    print(f"OS: {platform.system()} {platform.release()} | Python: {platform.python_version()}")
    print(f"Dataset: {len(samples)} points ({sum(labels)} anomalous, {len(labels) - sum(labels)} normal)")

    for name, cfg in configs.items():
        detector = DETECTOR_REGISTRY[name]
        tp = fp = tn = fn = 0
        eval_start = 30
        t0 = time.perf_counter()

        for idx in range(eval_start, len(samples)):
            window = samples[max(0, idx - cfg.window_size) : idx + 1]
            pred = detector.evaluate(window, cfg) is not None
            actual = labels[idx]
            if pred and actual:
                tp += 1
            elif pred and not actual:
                fp += 1
            elif not pred and actual:
                fn += 1
            else:
                tn += 1

        elapsed_s = time.perf_counter() - t0
        eval_count = len(samples) - eval_start
        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (
            2 * precision * recall / (precision + recall)
            if (precision + recall) > 0
            else 0.0
        )
        print(
            f"{name:17s} | TP={tp:2d} FP={fp:2d} TN={tn:3d} FN={fn:2d} | "
            f"P={precision:.3f} R={recall:.3f} F1={f1:.3f} | "
            f"{eval_count / elapsed_s:.0f} evals/s"
        )


if __name__ == "__main__":
    evaluate()
