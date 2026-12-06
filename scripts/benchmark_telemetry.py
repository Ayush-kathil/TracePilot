"""Reproducible telemetry ingestion and query benchmark script."""

import asyncio
import os
import platform
import statistics
import sys
import tempfile
import time
import uuid
from datetime import UTC, datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("SECRET_KEY", "benchmark-secret-key-at-least-32-chars-long")

from app.core.config import get_settings
from app.db.base import Base
from app.db.session import get_engine, get_session_factory, reset_db_engine
from app.telemetry.ingestion import ingest_logs, ingest_metrics, ingest_traces
from app.telemetry.query import query_logs


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, int(round((pct / 100.0) * (len(sorted_vals) - 1))))
    return round(sorted_vals[idx], 3)


async def run_benchmark(batch_size: int = 200, batches: int = 5) -> None:
    """Measure real ingestion throughput and query latency on a clean SQLite DB."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "bench.db")
        os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{db_path}"
        get_settings.cache_clear()
        reset_db_engine()

        engine = get_engine()
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        factory = get_session_factory()
        now = datetime.now(UTC).isoformat()

        log_latencies_ms: list[float] = []
        metric_latencies_ms: list[float] = []
        trace_latencies_ms: list[float] = []
        query_latencies_ms: list[float] = []

        for b in range(batches):
            log_batch = [
                {
                    "timestamp": now,
                    "level": "INFO",
                    "message": f"Benchmark log event {b}-{i}",
                    "service_name": "api-gateway",
                    "is_simulated": True,
                }
                for i in range(batch_size)
            ]
            metric_batch = [
                {
                    "metric_name": "http_request_duration_ms",
                    "service_name": "api-gateway",
                    "value": 25.0 + i,
                    "is_simulated": True,
                }
                for i in range(batch_size)
            ]
            trace_batch = [
                {
                    "trace_id": uuid.uuid4().hex,
                    "span_id": uuid.uuid4().hex[:16],
                    "service_name": "api-gateway",
                    "operation_name": "GET /bench",
                    "start_time": now,
                    "duration_ms": 12.5,
                    "is_simulated": True,
                }
                for _ in range(batch_size)
            ]

            async with factory() as session:
                t0 = time.perf_counter()
                await ingest_logs(session, log_batch)
                await session.commit()
                log_latencies_ms.append((time.perf_counter() - t0) * 1000.0)

                t1 = time.perf_counter()
                await ingest_metrics(session, metric_batch)
                await session.commit()
                metric_latencies_ms.append((time.perf_counter() - t1) * 1000.0)

                t2 = time.perf_counter()
                await ingest_traces(session, trace_batch)
                await session.commit()
                trace_latencies_ms.append((time.perf_counter() - t2) * 1000.0)

                t3 = time.perf_counter()
                await query_logs(session, service_name="api-gateway", limit=50)
                query_latencies_ms.append((time.perf_counter() - t3) * 1000.0)

        await engine.dispose()

        total_events = batch_size * batches
        print("=== TracePilot Telemetry Benchmark ===")
        print(f"OS/Arch: {platform.system()} {platform.release()} ({platform.machine()})")
        print(f"Python: {platform.python_version()}")
        print(f"Database: SQLite (aiosqlite)")
        print(f"Dataset: {batches} batches x {batch_size} records = {total_events} per signal")
        for label, lats in (
            ("Logs ingest", log_latencies_ms),
            ("Metrics ingest", metric_latencies_ms),
            ("Traces ingest", trace_latencies_ms),
        ):
            total_s = sum(lats) / 1000.0
            s = sorted(lats)
            print(
                f"{label}: {total_events / total_s:.1f} records/s | "
                f"p50={_percentile(s, 50)}ms p95={_percentile(s, 95)}ms p99={_percentile(s, 99)}ms"
            )
        qs = sorted(query_latencies_ms)
        print(
            f"Log query (limit=50): mean={statistics.mean(qs):.2f}ms "
            f"p50={_percentile(qs, 50)}ms p95={_percentile(qs, 95)}ms p99={_percentile(qs, 99)}ms"
        )


if __name__ == "__main__":
    asyncio.run(run_benchmark())
