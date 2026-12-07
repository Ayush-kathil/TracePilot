"""Reproducible HTTP ingestion benchmark for PostgreSQL + Redis (logs, metrics, traces)."""

import argparse
import asyncio
import json
import os
import platform
import statistics
import time
from datetime import UTC, datetime
from typing import Any

import httpx
from opentelemetry.proto.collector.logs.v1.logs_service_pb2 import ExportLogsServiceRequest
from opentelemetry.proto.collector.metrics.v1.metrics_service_pb2 import (
    ExportMetricsServiceRequest,
)
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest
from opentelemetry.proto.common.v1.common_pb2 import AnyValue, KeyValue
from opentelemetry.proto.logs.v1.logs_pb2 import LogRecord, ResourceLogs, ScopeLogs
from opentelemetry.proto.metrics.v1.metrics_pb2 import (
    Gauge,
    Metric,
    NumberDataPoint,
    ResourceMetrics,
    ScopeMetrics,
)
from opentelemetry.proto.resource.v1.resource_pb2 import Resource
from opentelemetry.proto.trace.v1.trace_pb2 import ResourceSpans, ScopeSpans, Span, Status


def _pct(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, int(round((pct / 100.0) * (len(sorted_vals) - 1))))
    return round(sorted_vals[idx], 2)


def _kv(k: str, v: str) -> KeyValue:
    return KeyValue(key=k, value=AnyValue(string_value=v))


def _make_logs_payload(batch_size: int) -> bytes:
    return ExportLogsServiceRequest(
        resource_logs=[
            ResourceLogs(
                resource=Resource(attributes=[_kv("service.name", "bench-svc")]),
                scope_logs=[
                    ScopeLogs(
                        log_records=[
                            LogRecord(
                                severity_text="INFO",
                                body=AnyValue(string_value=f"bench log {i}"),
                            )
                            for i in range(batch_size)
                        ]
                    )
                ],
            )
        ]
    ).SerializeToString()


def _make_metrics_payload(batch_size: int) -> bytes:
    now_ns = int(datetime.now(UTC).timestamp() * 1_000_000_000)
    return ExportMetricsServiceRequest(
        resource_metrics=[
            ResourceMetrics(
                resource=Resource(attributes=[_kv("service.name", "bench-svc")]),
                scope_metrics=[
                    ScopeMetrics(
                        metrics=[
                            Metric(
                                name="bench_gauge",
                                unit="1",
                                gauge=Gauge(
                                    data_points=[
                                        NumberDataPoint(
                                            as_double=float(i),
                                            time_unix_nano=now_ns,
                                        )
                                        for i in range(batch_size)
                                    ]
                                ),
                            )
                        ]
                    )
                ],
            )
        ]
    ).SerializeToString()


def _make_traces_payload(batch_size: int) -> bytes:
    now_ns = int(datetime.now(UTC).timestamp() * 1_000_000_000)
    return ExportTraceServiceRequest(
        resource_spans=[
            ResourceSpans(
                resource=Resource(attributes=[_kv("service.name", "bench-svc")]),
                scope_spans=[
                    ScopeSpans(
                        spans=[
                            Span(
                                trace_id=os.urandom(16),
                                span_id=os.urandom(8),
                                name=f"op-{i}",
                                start_time_unix_nano=now_ns - 5_000_000,
                                end_time_unix_nano=now_ns,
                                status=Status(code=Status.STATUS_CODE_OK),
                            )
                            for i in range(batch_size)
                        ]
                    )
                ],
            )
        ]
    ).SerializeToString()


async def _measure_redis_ping(redis_url: str) -> dict[str, float] | None:
    if not redis_url:
        return None
    from redis.asyncio import Redis

    client = Redis.from_url(redis_url, decode_responses=True)
    lat: list[float] = []
    try:
        for _ in range(20):
            t0 = time.perf_counter()
            await client.ping()
            lat.append((time.perf_counter() - t0) * 1000.0)
    finally:
        await client.aclose()
    lat.sort()
    return {"p50_ms": round(statistics.median(lat), 3), "p95_ms": _pct(lat, 95)}


async def _measure_pg_connections(database_url: str) -> int | None:
    if not database_url.startswith("postgresql"):
        return None
    import asyncpg

    raw_url = database_url.replace("postgresql+asyncpg://", "postgresql://")
    conn = await asyncpg.connect(raw_url)
    try:
        val = await conn.fetchval(
            "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database()"
        )
        return int(val or 0)
    finally:
        await conn.close()


def _setup_tenants(base_url: str) -> list[str]:
    c = httpx.Client(base_url=base_url, timeout=30)
    keys: list[str] = []
    for org_idx in range(2):
        email = f"perf_org{org_idx}_{int(time.time())}@example.com"
        c.post(
            "/api/v1/auth/register",
            json={"email": email, "full_name": f"Perf {org_idx}", "password": "StrongPass!123"},
        )
        tok = c.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "StrongPass!123"},
        ).json()["access_token"]
        h = {"Authorization": f"Bearer {tok}"}
        org_id = c.post(
            "/api/v1/organizations", json={"name": f"PerfOrg-{org_idx}"}, headers=h
        ).json()["id"]
        for p_idx in range(2):
            proj_id = c.post(
                f"/api/v1/organizations/{org_id}/projects",
                json={"name": f"Svc-{p_idx}", "environment": "production"},
                headers=h,
            ).json()["id"]
            key = c.post(
                f"/api/v1/projects/{proj_id}/credentials",
                json={"name": "perf-key"},
                headers=h,
            ).json()["plaintext_token"]
            keys.append(key)
    return keys


async def _run_scenario(
    ac: httpx.AsyncClient,
    keys: list[str],
    signal: str,
    path: str,
    batch_size: int,
    conc: int,
    total_reqs: int,
) -> dict[str, Any]:
    if signal == "logs":
        payload = _make_logs_payload(batch_size)
    elif signal == "metrics":
        payload = _make_metrics_payload(batch_size)
    else:
        payload = _make_traces_payload(batch_size)

    sem = asyncio.Semaphore(conc)
    latencies: list[float] = []
    errors = 0

    async def _send(k: str) -> None:
        nonlocal errors
        async with sem:
            t0 = time.perf_counter()
            try:
                r = await ac.post(
                    path,
                    content=payload,
                    headers={
                        "Authorization": f"Bearer {k}",
                        "Content-Type": "application/x-protobuf",
                    },
                )
                latencies.append((time.perf_counter() - t0) * 1000.0)
                if r.status_code != 200:
                    errors += 1
            except Exception:
                latencies.append((time.perf_counter() - t0) * 1000.0)
                errors += 1

    t_start = time.perf_counter()
    await asyncio.gather(*[_send(keys[i % len(keys)]) for i in range(total_reqs)])
    elapsed = time.perf_counter() - t_start
    latencies.sort()

    return {
        "signal": signal,
        "batch_size": batch_size,
        "concurrency": conc,
        "requests": total_reqs,
        "rps": round(total_reqs / elapsed, 2),
        "events_per_sec": round((total_reqs * batch_size) / elapsed, 2),
        "p50_ms": round(statistics.median(latencies), 2),
        "p95_ms": _pct(latencies, 95),
        "p99_ms": _pct(latencies, 99),
        "errors": errors,
        "error_rate": round(errors / total_reqs, 4),
    }


async def run_suite(base_url: str, database_url: str, redis_url: str) -> dict[str, Any]:
    keys = _setup_tenants(base_url)

    scenarios = [
        ("logs", "/v1/logs", 1, 1, 30),
        ("metrics", "/v1/metrics", 25, 10, 40),
        ("traces", "/v1/traces", 25, 10, 40),
        ("logs", "/v1/logs", 100, 25, 60),
    ]

    results: list[dict[str, Any]] = []
    async with httpx.AsyncClient(base_url=base_url, timeout=30) as ac:
        for signal, path, batch_size, conc, total_reqs in scenarios:
            row = await _run_scenario(ac, keys, signal, path, batch_size, conc, total_reqs)
            results.append(row)
            print("BENCH_ROW:", json.dumps(row))

    redis_stats = await _measure_redis_ping(redis_url)
    pg_conns = await _measure_pg_connections(database_url)
    return {
        "timestamp": datetime.now(UTC).isoformat(),
        "environment": {
            "os": f"{platform.system()} {platform.release()}",
            "python": platform.python_version(),
            "cpus": os.cpu_count(),
            "orgs": 2,
            "projects": 4,
        },
        "redis_ping": redis_stats,
        "pg_active_connections": pg_conns,
        "scenarios": results,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--database-url", default=os.environ.get("DATABASE_URL", ""))
    parser.add_argument("--redis-url", default=os.environ.get("REDIS_URL", ""))
    parser.add_argument("--output", default="benchmark_results.json")
    args = parser.parse_args()

    summary = asyncio.run(run_suite(args.base_url, args.database_url, args.redis_url))
    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    print(f"Wrote benchmark results -> {args.output}")
    total_errors = sum(int(s.get("errors", 0)) for s in summary.get("scenarios", []))
    if total_errors > 0:
        raise SystemExit(f"Benchmark recorded {total_errors} HTTP errors")


if __name__ == "__main__":
    main()
