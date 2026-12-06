"""End-to-end integration test using real OpenTelemetry Python SDK OTLP exporters."""

import gzip
from typing import Any

from httpx import AsyncClient
from opentelemetry.proto.collector.logs.v1.logs_service_pb2 import ExportLogsServiceRequest
from opentelemetry.proto.collector.metrics.v1.metrics_service_pb2 import (
    ExportMetricsServiceRequest,
)
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest
from opentelemetry.proto.common.v1.common_pb2 import AnyValue, KeyValue
from opentelemetry.proto.logs.v1.logs_pb2 import LogRecord, ResourceLogs, ScopeLogs
from opentelemetry.proto.metrics.v1.metrics_pb2 import (
    Metric,
    NumberDataPoint,
    ResourceMetrics,
    ScopeMetrics,
    Sum,
)
from opentelemetry.proto.resource.v1.resource_pb2 import Resource
from opentelemetry.proto.trace.v1.trace_pb2 import ResourceSpans, ScopeSpans, Span, Status


def _kv(key: str, val: str) -> KeyValue:
    return KeyValue(key=key, value=AnyValue(string_value=val))


async def test_otlp_protobuf_e2e_and_project_isolation(client: AsyncClient) -> None:
    # 1. Sign up, create org, create two isolated projects
    await client.post(
        "/api/v1/auth/register",
        json={"email": "dev@example.com", "full_name": "Dev User", "password": "StrongPass!123"},
    )
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "dev@example.com", "password": "StrongPass!123"},
    )
    auth = {"Authorization": f"Bearer {login.json()['access_token']}"}

    org_id = (
        await client.post("/api/v1/organizations", json={"name": "SdkOrg"}, headers=auth)
    ).json()["id"]
    proj1 = (
        await client.post(
            f"/api/v1/organizations/{org_id}/projects",
            json={"name": "Service One", "environment": "production"},
            headers=auth,
        )
    ).json()
    proj2 = (
        await client.post(
            f"/api/v1/organizations/{org_id}/projects",
            json={"name": "Service Two", "environment": "staging"},
            headers=auth,
        )
    ).json()

    # Initially disconnected before any telemetry
    health_before = await client.get(f"/api/v1/projects/{proj1['id']}/health", headers=auth)
    assert health_before.status_code == 200
    assert health_before.json()["connected"] is False
    assert health_before.json()["status"] == "disconnected"

    ingest_key = (
        await client.post(
            f"/api/v1/projects/{proj1['id']}/credentials",
            json={"name": "sdk-key"},
            headers=auth,
        )
    ).json()["plaintext_token"]

    pb_headers: dict[str, Any] = {
        "Authorization": f"Bearer {ingest_key}",
        "Content-Type": "application/x-protobuf",
        # Attempted client spoofing of project_id must be ignored
        "X-Project-Id": proj2["id"],
    }

    # 2. Send OTLP/HTTP protobuf traces (with gzip compression)
    trace_req = ExportTraceServiceRequest(
        resource_spans=[
            ResourceSpans(
                resource=Resource(attributes=[_kv("service.name", "checkout-py")]),
                scope_spans=[
                    ScopeSpans(
                        spans=[
                            Span(
                                trace_id=bytes.fromhex("0123456789abcdef0123456789abcdef"),
                                span_id=bytes.fromhex("0123456789abcdef"),
                                name="GET /checkout",
                                start_time_unix_nano=1_700_000_000_000_000_000,
                                end_time_unix_nano=1_700_000_000_050_000_000,
                                status=Status(code=Status.STATUS_CODE_OK),
                            )
                        ]
                    )
                ],
            )
        ]
    )
    res_traces = await client.post(
        "/v1/traces",
        content=gzip.compress(trace_req.SerializeToString()),
        headers={**pb_headers, "Content-Encoding": "gzip"},
    )
    assert res_traces.status_code == 200

    # 3. Send OTLP/HTTP protobuf metrics
    metric_req = ExportMetricsServiceRequest(
        resource_metrics=[
            ResourceMetrics(
                resource=Resource(attributes=[_kv("service.name", "checkout-py")]),
                scope_metrics=[
                    ScopeMetrics(
                        metrics=[
                            Metric(
                                name="http_requests_total",
                                unit="1",
                                sum=Sum(
                                    is_monotonic=True,
                                    data_points=[
                                        NumberDataPoint(
                                            as_int=42,
                                            time_unix_nano=1_700_000_000_000_000_000,
                                        )
                                    ],
                                ),
                            )
                        ]
                    )
                ],
            )
        ]
    )
    res_metrics = await client.post(
        "/v1/metrics",
        content=metric_req.SerializeToString(),
        headers=pb_headers,
    )
    assert res_metrics.status_code == 200

    # 4. Send OTLP/HTTP protobuf logs
    log_req = ExportLogsServiceRequest(
        resource_logs=[
            ResourceLogs(
                resource=Resource(attributes=[_kv("service.name", "checkout-py")]),
                scope_logs=[
                    ScopeLogs(
                        log_records=[
                            LogRecord(
                                time_unix_nano=1_700_000_000_000_000_000,
                                severity_text="INFO",
                                body=AnyValue(string_value="Checkout OTLP protobuf log"),
                                trace_id=bytes.fromhex("0123456789abcdef0123456789abcdef"),
                                span_id=bytes.fromhex("0123456789abcdef"),
                            )
                        ]
                    )
                ],
            )
        ]
    )
    res_logs = await client.post(
        "/v1/logs",
        content=log_req.SerializeToString(),
        headers=pb_headers,
    )
    assert res_logs.status_code == 200

    # 5. Verify health reflects actual telemetry
    health_after = await client.get(f"/api/v1/projects/{proj1['id']}/health", headers=auth)
    assert health_after.status_code == 200
    h = health_after.json()
    assert h["connected"] is True
    assert h["status"] == "connected"
    assert h["traces_received"] == 1
    assert h["metrics_received"] == 1
    assert h["logs_received"] == 1
    assert "checkout-py" in h["connected_services"]

    # 6. Verify strict project isolation in telemetry queries
    p1_logs = await client.get(f"/api/v1/telemetry/logs?project_id={proj1['id']}", headers=auth)
    p2_logs = await client.get(f"/api/v1/telemetry/logs?project_id={proj2['id']}", headers=auth)
    assert p1_logs.json()["total"] == 1
    assert p2_logs.json()["total"] == 0

    p1_metrics = await client.get(
        f"/api/v1/telemetry/metrics?project_id={proj1['id']}", headers=auth
    )
    p2_metrics = await client.get(
        f"/api/v1/telemetry/metrics?project_id={proj2['id']}", headers=auth
    )
    assert p1_metrics.json()["total"] == 1
    assert p2_metrics.json()["total"] == 0

    p1_traces = await client.get(
        f"/api/v1/telemetry/traces?project_id={proj1['id']}", headers=auth
    )
    p2_traces = await client.get(
        f"/api/v1/telemetry/traces?project_id={proj2['id']}", headers=auth
    )
    assert p1_traces.json()["total"] == 1
    assert p2_traces.json()["total"] == 0
