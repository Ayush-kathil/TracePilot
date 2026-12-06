"""Reproducible OTLP/HTTP ingestion benchmark across batch sizes and concurrency."""

import asyncio
import os
import platform
import statistics
import time
import tracemalloc

from httpx import ASGITransport, AsyncClient
from opentelemetry.proto.collector.logs.v1.logs_service_pb2 import ExportLogsServiceRequest
from opentelemetry.proto.common.v1.common_pb2 import AnyValue, KeyValue
from opentelemetry.proto.logs.v1.logs_pb2 import LogRecord, ResourceLogs, ScopeLogs
from opentelemetry.proto.resource.v1.resource_pb2 import Resource

from app.core.config import get_settings
from app.db.base import Base
from app.db.session import get_engine, reset_db_engine
from app.main import create_app
from app.otlp.limiter import otlp_limiter


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, int(round((pct / 100.0) * (len(sorted_vals) - 1))))
    return sorted_vals[idx]


def _make_pb_log_batch(batch_size: int) -> bytes:
    records = [
        LogRecord(
            severity_text="INFO",
            body=AnyValue(string_value=f"Benchmark OTLP log event #{i}"),
        )
        for i in range(batch_size)
    ]
    req = ExportLogsServiceRequest(
        resource_logs=[
            ResourceLogs(
                resource=Resource(
                    attributes=[
                        KeyValue(key="service.name", value=AnyValue(string_value="bench-svc"))
                    ]
                ),
                scope_logs=[ScopeLogs(log_records=records)],
            )
        ]
    )
    return req.SerializeToString()


async def run_benchmark() -> None:
    os.environ["APP_ENV"] = "test"
    os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./bench_otlp.db"
    os.environ["DETECTION_ENABLED"] = "false"
    get_settings.cache_clear()
    reset_db_engine()
    settings = get_settings()
    settings.otlp_rate_limit_per_minute = 100_000
    settings.otlp_default_daily_quota = 10_000_000

    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    app = create_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        await client.post(
            "/api/v1/auth/register",
            json={"email": "bench@example.com", "full_name": "Bench", "password": "StrongPass!123"},
        )
        tok = (
            await client.post(
                "/api/v1/auth/login",
                json={"email": "bench@example.com", "password": "StrongPass!123"},
            )
        ).json()["access_token"]
        h = {"Authorization": f"Bearer {tok}"}
        org_id = (
            await client.post("/api/v1/organizations", json={"name": "BenchOrg"}, headers=h)
        ).json()["id"]
        proj_id = (
            await client.post(
                f"/api/v1/organizations/{org_id}/projects",
                json={"name": "BenchProj", "environment": "production"},
                headers=h,
            )
        ).json()["id"]
        key = (
            await client.post(
                f"/api/v1/projects/{proj_id}/credentials",
                json={"name": "bench-key"},
                headers=h,
            )
        ).json()["plaintext_token"]

        pb_headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/x-protobuf"}

        print(
            f"Hardware/Runtime: {platform.system()} {platform.release()} | "
            f"Python {platform.python_version()} | CPU count={os.cpu_count()} | "
            f"DB=SQLite (aiosqlite), Limiter=In-Memory"
        )

        tracemalloc.start()
        for batch_size, concurrency, total_reqs in [(1, 1, 30), (10, 5, 40), (50, 10, 50)]:
            otlp_limiter.clear()
            payload = _make_pb_log_batch(batch_size)
            sem = asyncio.Semaphore(concurrency)
            latencies_ms: list[float] = []
            errors = 0

            async def _send() -> None:
                nonlocal errors
                async with sem:
                    t0 = time.perf_counter()
                    res = await client.post("/v1/logs", content=payload, headers=pb_headers)
                    latencies_ms.append((time.perf_counter() - t0) * 1000.0)
                    if res.status_code != 200:
                        errors += 1

            t_start = time.perf_counter()
            await asyncio.gather(*[_send() for _ in range(total_reqs)])
            elapsed = time.perf_counter() - t_start

            latencies_ms.sort()
            rps = total_reqs / elapsed
            eps = (total_reqs * batch_size) / elapsed
            p50 = statistics.median(latencies_ms)
            p95 = _percentile(latencies_ms, 95)
            p99 = _percentile(latencies_ms, 99)
            print(
                f"batch={batch_size:<3} conc={concurrency:<2} reqs={total_reqs:<3} | "
                f"RPS={rps:6.1f} EPS={eps:8.1f} | "
                f"p50={p50:6.2f}ms p95={p95:6.2f}ms p99={p99:6.2f}ms | errors={errors}"
            )
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        print(f"Peak traced Python memory: {peak / (1024 * 1024):.2f} MiB")

    await engine.dispose()
    if os.path.exists("bench_otlp.db"):
        os.remove("bench_otlp.db")


if __name__ == "__main__":
    asyncio.run(run_benchmark())
