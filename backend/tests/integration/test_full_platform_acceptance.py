"""Phase M Full-Stack Acceptance Test: OTLP -> Detection -> Incident -> RCA -> Remediation."""

import json
from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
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
from sqlalchemy import select

from app.db.session import get_session_factory
from app.models.user import Role, User, UserRole


def _kv(k: str, v: str) -> KeyValue:
    return KeyValue(key=k, value=AnyValue(string_value=v))


async def test_complete_customer_to_recovery_acceptance(client: AsyncClient) -> None:
    report: dict[str, object] = {}

    # 1. Register & promote operator (sre+admin) + second tenant user for isolation check
    await client.post(
        "/api/v1/auth/register",
        json={
            "email": "sre_e2e@example.com",
            "full_name": "SRE Operator",
            "password": "StrongPass!123",
        },
    )
    async with get_session_factory()() as session:
        user = (
            await session.execute(select(User).where(User.email == "sre_e2e@example.com"))
        ).scalar_one()
        sre_role = (await session.execute(select(Role).where(Role.name == "sre"))).scalar_one()
        session.add(UserRole(user_id=user.id, role_id=sre_role.id))
        await session.commit()

    tok = (
        await client.post(
            "/api/v1/auth/login",
            json={"email": "sre_e2e@example.com", "password": "StrongPass!123"},
        )
    ).json()["access_token"]
    auth = {"Authorization": f"Bearer {tok}"}

    await client.post(
        "/api/v1/auth/register",
        json={
            "email": "other_e2e@example.com",
            "full_name": "Other User",
            "password": "StrongPass!123",
        },
    )
    async with get_session_factory()() as session:
        other_user = (
            await session.execute(select(User).where(User.email == "other_e2e@example.com"))
        ).scalar_one()
        sre_role = (await session.execute(select(Role).where(Role.name == "sre"))).scalar_one()
        session.add(UserRole(user_id=other_user.id, role_id=sre_role.id))
        await session.commit()
    other_tok = (
        await client.post(
            "/api/v1/auth/login",
            json={"email": "other_e2e@example.com", "password": "StrongPass!123"},
        )
    ).json()["access_token"]
    other_auth = {"Authorization": f"Bearer {other_tok}"}

    # 2. Create Org, Project, and Ingestion Credential
    org_id = (
        await client.post("/api/v1/organizations", json={"name": "AcceptanceOrg"}, headers=auth)
    ).json()["id"]
    proj_id = (
        await client.post(
            f"/api/v1/organizations/{org_id}/projects",
            json={"name": "Checkout Prod", "environment": "production"},
            headers=auth,
        )
    ).json()["id"]
    cred = (
        await client.post(
            f"/api/v1/projects/{proj_id}/credentials",
            json={"name": "acceptance-key"},
            headers=auth,
        )
    ).json()
    ingest_key = cred["plaintext_token"]
    cred_id = cred["id"]
    pb_headers = {"Authorization": f"Bearer {ingest_key}", "Content-Type": "application/x-protobuf"}

    # 3. Export real OTLP traces, metrics (baseline + anomaly spike), and logs
    now_ns = int(datetime.now(UTC).timestamp() * 1_000_000_000)
    trace_req = ExportTraceServiceRequest(
        resource_spans=[
            ResourceSpans(
                resource=Resource(attributes=[_kv("service.name", "api-gateway")]),
                scope_spans=[
                    ScopeSpans(
                        spans=[
                            Span(
                                trace_id=bytes.fromhex("abcdef0123456789abcdef0123456789"),
                                span_id=bytes.fromhex("abcdef0123456789"),
                                name="GET /checkout",
                                start_time_unix_nano=now_ns - 900_000_000,
                                end_time_unix_nano=now_ns,
                                status=Status(code=Status.STATUS_CODE_ERROR),
                            )
                        ]
                    )
                ],
            )
        ]
    )
    assert (
        await client.post("/v1/traces", content=trace_req.SerializeToString(), headers=pb_headers)
    ).status_code == 200

    log_req = ExportLogsServiceRequest(
        resource_logs=[
            ResourceLogs(
                resource=Resource(attributes=[_kv("service.name", "api-gateway")]),
                scope_logs=[
                    ScopeLogs(
                        log_records=[
                            LogRecord(
                                time_unix_nano=now_ns,
                                severity_text="ERROR",
                                body=AnyValue(
                                    string_value="Upstream timeout calling payment-service"
                                ),
                                trace_id=bytes.fromhex("abcdef0123456789abcdef0123456789"),
                            )
                        ]
                    )
                ],
            )
        ]
    )
    assert (
        await client.post("/v1/logs", content=log_req.SerializeToString(), headers=pb_headers)
    ).status_code == 200

    # Send 8 baseline error_rate points (0.01) followed by elevated anomaly spike (0.25)
    base_ts = datetime.now(UTC) - timedelta(minutes=10)
    points = [
        NumberDataPoint(
            as_double=0.01 if i < 7 else 0.25,
            time_unix_nano=int((base_ts + timedelta(minutes=i)).timestamp() * 1_000_000_000),
        )
        for i in range(9)
    ]
    metric_req = ExportMetricsServiceRequest(
        resource_metrics=[
            ResourceMetrics(
                resource=Resource(attributes=[_kv("service.name", "api-gateway")]),
                scope_metrics=[
                    ScopeMetrics(
                        metrics=[
                            Metric(
                                name="error_rate",
                                unit="1",
                                gauge=Gauge(data_points=points),
                            )
                        ]
                    )
                ],
            )
        ]
    )
    assert (
        await client.post("/v1/metrics", content=metric_req.SerializeToString(), headers=pb_headers)
    ).status_code == 200

    # Verify tenant isolation
    assert (
        await client.get(
            f"/api/v1/telemetry/logs?project_id={proj_id}",
            headers={"Authorization": f"Bearer {other_tok}"},
        )
    ).status_code == 404
    report["otlp_ingestion_and_isolation"] = "PASS"

    # 4. Run detection pipeline -> verify incident creation
    det = await client.post("/api/v1/detection/run", headers=auth)
    assert det.status_code == 200
    assert det.json()["anomalies_created"] >= 1
    incidents = (await client.get("/api/v1/incidents", headers=auth)).json()["items"]
    assert len(incidents) >= 1
    incident_id = incidents[0]["id"]
    report["detection_and_incident"] = "PASS"

    # 5. Start AI Investigation -> verify evidence & RCA
    inv = await client.post(
        f"/api/v1/incidents/{incident_id}/investigations",
        json={"auto_run": True},
        headers=auth,
    )
    assert inv.status_code == 201
    inv_data = inv.json()
    assert len(inv_data["evidence"]) >= 1
    assert inv_data["root_causes"]
    report["investigation_and_rca"] = "PASS"

    # 6. Propose, Submit, Approve (by second SRE), Execute, and Verify Remediation
    prop = await client.post(
        f"/api/v1/incidents/{incident_id}/remediations",
        json={"investigation_id": inv_data["id"]},
        headers=auth,
    )
    assert prop.status_code == 201
    proposal_id = prop.json()["id"]

    if prop.json()["status"] == "DRAFT":
        sub_res = await client.post(
            f"/api/v1/remediations/{proposal_id}/submit", headers=auth
        )
        assert sub_res.status_code == 200

    app_res = await client.post(
        f"/api/v1/remediations/{proposal_id}/approve",
        json={"reason": "Approved in acceptance test"},
        headers=other_auth,
    )
    assert app_res.status_code == 200

    exec_res = await client.post(f"/api/v1/remediations/{proposal_id}/execute", headers=auth)
    assert exec_res.status_code == 200

    ver_res = await client.post(f"/api/v1/remediations/{proposal_id}/verify", headers=auth)
    assert ver_res.status_code == 200
    report["remediation_and_verification"] = ver_res.json()["status"]
    inc_after = (await client.get(f"/api/v1/incidents/{incident_id}", headers=auth)).json()
    report["incident_status_after_recovery"] = inc_after["status"]

    # 7. Revoke credential and confirm subsequent ingestion rejected
    assert (
        await client.post(
            f"/api/v1/projects/{proj_id}/credentials/{cred_id}/revoke", headers=auth
        )
    ).status_code == 200
    assert (
        await client.post(
            "/v1/traces",
            content=trace_req.SerializeToString(),
            headers=pb_headers,
        )
    ).status_code == 401
    report["credential_revocation"] = "PASS"

    print("ACCEPTANCE_REPORT:", json.dumps(report))
