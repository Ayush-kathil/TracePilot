"""Concurrency, multi-worker lock, duplicate OTLP, and DB outage resilience tests."""

import asyncio
from typing import Any

import pytest
from httpx import AsyncClient
from opentelemetry.proto.collector.logs.v1.logs_service_pb2 import ExportLogsServiceRequest
from opentelemetry.proto.common.v1.common_pb2 import AnyValue, KeyValue
from opentelemetry.proto.logs.v1.logs_pb2 import LogRecord, ResourceLogs, ScopeLogs
from opentelemetry.proto.resource.v1.resource_pb2 import Resource
from sqlalchemy.exc import OperationalError

from app.detection.scheduler import DetectionScheduler


async def _register_project(client: AsyncClient, email: str) -> tuple[str, str, str]:
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "Resilience User", "password": "StrongPass!123"},
    )
    tok = (
        await client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "StrongPass!123"},
        )
    ).json()["access_token"]
    h = {"Authorization": f"Bearer {tok}"}
    org_id = (
        await client.post("/api/v1/organizations", json={"name": f"Org-{email}"}, headers=h)
    ).json()["id"]
    proj_id = (
        await client.post(
            f"/api/v1/organizations/{org_id}/projects",
            json={"name": "ResProj", "environment": "production"},
            headers=h,
        )
    ).json()["id"]
    key = (
        await client.post(
            f"/api/v1/projects/{proj_id}/credentials",
            json={"name": "res-key"},
            headers=h,
        )
    ).json()["plaintext_token"]
    return tok, proj_id, key


async def test_concurrent_first_ingest_and_cross_tenant_isolation(client: AsyncClient) -> None:
    tok_a, proj_a, key_a = await _register_project(client, "conc_a@example.com")
    tok_b, proj_b, key_b = await _register_project(client, "conc_b@example.com")

    payload_a = ExportLogsServiceRequest(
        resource_logs=[
            ResourceLogs(
                resource=Resource(
                    attributes=[
                        KeyValue(
                            key="service.name", value=AnyValue(string_value="shared-svc-name")
                        )
                    ]
                ),
                scope_logs=[
                    ScopeLogs(
                        log_records=[
                            LogRecord(
                                severity_text="INFO",
                                body=AnyValue(string_value="tenant-A-secret-data"),
                            )
                        ]
                    )
                ],
            )
        ]
    ).SerializeToString()
    payload_b = ExportLogsServiceRequest(
        resource_logs=[
            ResourceLogs(
                resource=Resource(
                    attributes=[
                        KeyValue(
                            key="service.name", value=AnyValue(string_value="shared-svc-name")
                        )
                    ]
                ),
                scope_logs=[
                    ScopeLogs(
                        log_records=[
                            LogRecord(
                                severity_text="INFO",
                                body=AnyValue(string_value="tenant-B-secret-data"),
                            )
                        ]
                    )
                ],
            )
        ]
    ).SerializeToString()

    # Concurrent first-ever ingestion for identical service name across both projects
    responses = await asyncio.gather(
        *[
            client.post(
                "/v1/logs",
                content=payload_a if i % 2 == 0 else payload_b,
                headers={
                    "Authorization": f"Bearer {key_a if i % 2 == 0 else key_b}",
                    "Content-Type": "application/x-protobuf",
                },
            )
            for i in range(6)
        ]
    )
    assert all(r.status_code == 200 for r in responses)

    logs_a = (
        await client.get(
            f"/api/v1/telemetry/logs?project_id={proj_a}",
            headers={"Authorization": f"Bearer {tok_a}"},
        )
    ).json()
    logs_b = (
        await client.get(
            f"/api/v1/telemetry/logs?project_id={proj_b}",
            headers={"Authorization": f"Bearer {tok_b}"},
        )
    ).json()
    assert logs_a["total"] == 3
    assert logs_b["total"] == 3
    assert all("tenant-A" in item["message"] for item in logs_a["items"])
    assert all("tenant-B" in item["message"] for item in logs_b["items"])


async def test_multi_worker_scheduler_contention_runs_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.detection import scheduler as sched_mod

    lock_store: dict[str, str] = {}

    class _ContendedRedis:
        async def set(self, key: str, val: str, nx: bool = False, ex: int | None = None) -> bool:
            if nx and key in lock_store:
                return False
            lock_store[key] = val
            return True

        async def eval(self, _script: str, _n: int, key: str, owner: str) -> int:
            if lock_store.get(key) == owner:
                del lock_store[key]
                return 1
            return 0

    monkeypatch.setattr(sched_mod, "get_redis_client", lambda: _ContendedRedis())
    executions = 0

    async def _slow_cycle(_session: Any, trigger: str = "scheduled") -> None:
        nonlocal executions
        executions += 1
        await asyncio.sleep(0.05)

    monkeypatch.setattr(sched_mod, "run_detection_cycle", _slow_cycle)
    workers = [DetectionScheduler() for _ in range(4)]
    results = await asyncio.gather(*[w.run_once_with_lock(lease_seconds=30) for w in workers])
    assert sum(1 for r in results if r) == 1
    assert executions == 1


async def test_database_outage_returns_503(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.api.v1 import health as health_mod

    async def _boom(*_args: Any, **_kwargs: Any) -> None:
        raise OperationalError("SELECT 1", {}, Exception("connection refused"))

    # Health check returns 503 degraded when DB is down
    monkeypatch.setattr(health_mod.AsyncSession, "execute", _boom)
    res = await client.get("/health")
    assert res.status_code == 503
