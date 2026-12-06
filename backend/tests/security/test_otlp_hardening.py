"""Adversarial OTLP hardening tests: gzip bombs, partial_success, concurrent quota, /metrics."""

import asyncio
import gzip

from httpx import AsyncClient
from opentelemetry.proto.collector.metrics.v1.metrics_service_pb2 import (
    ExportMetricsServiceRequest,
    ExportMetricsServiceResponse,
)
from opentelemetry.proto.common.v1.common_pb2 import AnyValue, KeyValue
from opentelemetry.proto.metrics.v1.metrics_pb2 import (
    Metric,
    NumberDataPoint,
    ResourceMetrics,
    ScopeMetrics,
    Sum,
)
from opentelemetry.proto.resource.v1.resource_pb2 import Resource
from sqlalchemy import update

from app.core.config import get_settings
from app.db.session import get_session_factory
from app.otlp.limiter import otlp_limiter
from app.tenants.models import Organization


async def _setup_project_key(client: AsyncClient, email: str) -> tuple[str, str]:
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "Hardening User", "password": "StrongPass!123"},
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
            json={"name": "HardeningProj", "environment": "production"},
            headers=h,
        )
    ).json()["id"]
    key = (
        await client.post(
            f"/api/v1/projects/{proj_id}/credentials",
            json={"name": "hardening-key"},
            headers=h,
        )
    ).json()["plaintext_token"]
    return org_id, key


async def test_gzip_bomb_malformed_gzip_and_metrics_auth(client: AsyncClient) -> None:
    otlp_limiter.clear()
    settings = get_settings()
    orig_max = settings.max_payload_bytes
    orig_metrics_tok = settings.metrics_auth_token

    try:
        _org_id, key = await _setup_project_key(client, "bomb@example.com")
        headers = {
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "Content-Encoding": "gzip",
        }

        # Malformed gzip -> 400
        bad_gz = await client.post("/v1/logs", content=b"not-gzip", headers=headers)
        assert bad_gz.status_code == 400

        # Gzip decompression bomb: small compressed payload (~1.5 KB) expanding to 1 MB > 4*1024
        settings.max_payload_bytes = 2048
        bomb = gzip.compress(b"A" * 1_000_000)
        assert len(bomb) <= settings.max_payload_bytes
        bomb_res = await client.post("/v1/logs", content=bomb, headers=headers)
        assert bomb_res.status_code == 413

        # /metrics auth guard
        settings.metrics_auth_token = "scrape-secret-123"
        assert (await client.get("/metrics")).status_code == 401
        assert (
            await client.get("/metrics", headers={"Authorization": "Bearer scrape-secret-123"})
        ).status_code == 200
    finally:
        settings.max_payload_bytes = orig_max
        settings.metrics_auth_token = orig_metrics_tok
        otlp_limiter.clear()


async def test_otlp_partial_success_and_concurrent_quota(client: AsyncClient) -> None:
    otlp_limiter.clear()
    org_id, key = await _setup_project_key(client, "partial@example.com")
    pb_headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/x-protobuf"}

    # 1 valid metric + 1 invalid metric (empty metric_name) -> 200 with partial_success
    req = ExportMetricsServiceRequest(
        resource_metrics=[
            ResourceMetrics(
                resource=Resource(
                    attributes=[KeyValue(key="service.name", value=AnyValue(string_value="svc"))]
                ),
                scope_metrics=[
                    ScopeMetrics(
                        metrics=[
                            Metric(
                                name="valid_metric",
                                unit="1",
                                sum=Sum(
                                    is_monotonic=True,
                                    data_points=[NumberDataPoint(as_int=1)],
                                ),
                            ),
                            Metric(
                                name="",
                                unit="1",
                                sum=Sum(
                                    is_monotonic=True,
                                    data_points=[NumberDataPoint(as_int=2)],
                                ),
                            ),
                        ]
                    )
                ],
            )
        ]
    )
    res = await client.post("/v1/metrics", content=req.SerializeToString(), headers=pb_headers)
    assert res.status_code == 200
    parsed = ExportMetricsServiceResponse()
    parsed.ParseFromString(res.content)
    assert parsed.partial_success.rejected_data_points == 1

    # All-rejected batch -> 400
    bad_req = ExportMetricsServiceRequest(
        resource_metrics=[
            ResourceMetrics(
                resource=Resource(
                    attributes=[KeyValue(key="service.name", value=AnyValue(string_value="svc"))]
                ),
                scope_metrics=[
                    ScopeMetrics(
                        metrics=[
                            Metric(
                                name="",
                                unit="1",
                                sum=Sum(
                                    is_monotonic=True,
                                    data_points=[NumberDataPoint(as_int=2)],
                                ),
                            )
                        ]
                    )
                ],
            )
        ]
    )
    bad_res = await client.post(
        "/v1/metrics", content=bad_req.SerializeToString(), headers=pb_headers
    )
    assert bad_res.status_code == 400

    # Concurrent quota enforcement: set daily_quota_events=3, send 5 concurrent single-metric reqs
    otlp_limiter.clear()
    async with get_session_factory()() as session:
        await session.execute(
            update(Organization).where(Organization.id == org_id).values(daily_quota_events=3)
        )
        await session.commit()

    one_req = ExportMetricsServiceRequest(
        resource_metrics=[
            ResourceMetrics(
                resource=Resource(
                    attributes=[KeyValue(key="service.name", value=AnyValue(string_value="svc"))]
                ),
                scope_metrics=[
                    ScopeMetrics(
                        metrics=[
                            Metric(
                                name="concurrent_metric",
                                unit="1",
                                sum=Sum(
                                    is_monotonic=True,
                                    data_points=[NumberDataPoint(as_int=1)],
                                ),
                            )
                        ]
                    )
                ],
            )
        ]
    ).SerializeToString()

    responses = await asyncio.gather(
        *[client.post("/v1/metrics", content=one_req, headers=pb_headers) for _ in range(5)]
    )
    ok_count = sum(1 for r in responses if r.status_code == 200)
    throttled_count = sum(1 for r in responses if r.status_code == 429)
    assert ok_count == 2  # 1 already accepted from partial_success above + 2 = 3 quota
    assert throttled_count == 3
