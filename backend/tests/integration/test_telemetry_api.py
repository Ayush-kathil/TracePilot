"""Integration and security tests for telemetry ingestion, query, and retention APIs."""

from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.db.session import get_session_factory
from app.models.user import Role, User, UserRole


async def _create_sre_headers(client: AsyncClient) -> dict[str, str]:
    await client.post(
        "/api/v1/auth/register",
        json={
            "email": "sre@tracepilot.local",
            "full_name": "SRE Engineer",
            "password": "StrongPassword123!",
        },
    )
    factory = get_session_factory()
    async with factory() as session:
        user = (
            await session.execute(select(User).where(User.email == "sre@tracepilot.local"))
        ).scalar_one()
        sre_role = (await session.execute(select(Role).where(Role.name == "sre"))).scalar_one()
        session.add(UserRole(user_id=user.id, role_id=sre_role.id))
        await session.commit()

    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "sre@tracepilot.local", "password": "StrongPassword123!"},
    )
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


@pytest.mark.asyncio
async def test_telemetry_ingestion_redaction_query_and_retention(client: AsyncClient) -> None:
    # Unauthenticated ingestion must fail
    unauth = await client.post(
        "/api/v1/telemetry/logs",
        json={"records": [{"message": "hi", "service_name": "api-gateway"}]},
    )
    assert unauth.status_code == 401

    headers = await _create_sre_headers(client)
    now = datetime.now(UTC)
    old_ts = (now - timedelta(hours=200)).isoformat()

    # Partial success batch: 2 valid (1 with secret, 1 old for retention) + 1 invalid
    log_resp = await client.post(
        "/api/v1/telemetry/logs",
        headers=headers,
        json={
            "records": [
                {
                    "timestamp": now.isoformat(),
                    "level": "ERROR",
                    "message": "Auth failed with Bearer secretTokenXYZ",
                    "service_name": "api-gateway",
                    "trace_id": "1111222233334444",
                    "span_id": "aaaa1111",
                    "attributes": {"password": "my-secret-password", "route": "/pay"},
                    "is_simulated": True,
                },
                {
                    "timestamp": old_ts,
                    "level": "INFO",
                    "message": "Old startup log",
                    "service_name": "api-gateway",
                },
                {
                    "level": "INVALID_LEVEL",
                    "message": "Bad record",
                    "service_name": "api-gateway",
                },
            ]
        },
    )
    assert log_resp.status_code == 200
    body = log_resp.json()
    assert body["accepted"] == 2
    assert body["rejected"] == 1
    assert body["redacted"] == 1
    assert body["status"] == "partial_success"

    # Query logs and verify secret was redacted before persistence
    q_logs = await client.get(
        "/api/v1/telemetry/logs",
        headers=headers,
        params={"service_name": "api-gateway", "level": "ERROR", "is_simulated": True},
    )
    assert q_logs.status_code == 200
    items = q_logs.json()["items"]
    assert len(items) == 1
    assert "secretTokenXYZ" not in items[0]["message"]
    assert items[0]["attributes"]["password"] == "[REDACTED]"
    assert items[0]["attributes"]["route"] == "/pay"

    # Ingest metrics and query
    m_resp = await client.post(
        "/api/v1/telemetry/metrics",
        headers=headers,
        json={
            "records": [
                {
                    "metric_name": "http_request_duration_ms",
                    "service_name": "api-gateway",
                    "value": 245.5,
                    "metric_type": "histogram",
                    "unit": "ms",
                    "labels": {"route": "/checkout"},
                    "is_simulated": True,
                }
            ]
        },
    )
    assert m_resp.status_code == 200
    assert m_resp.json()["accepted"] == 1

    q_metrics = await client.get(
        "/api/v1/telemetry/metrics",
        headers=headers,
        params={"metric_name": "http_request_duration_ms"},
    )
    assert q_metrics.status_code == 200
    assert q_metrics.json()["total"] == 1

    # Ingest distributed trace spans (root + child) and query detail
    t_resp = await client.post(
        "/api/v1/telemetry/traces",
        headers=headers,
        json={
            "records": [
                {
                    "trace_id": "1111222233334444",
                    "span_id": "aaaa1111",
                    "parent_span_id": None,
                    "service_name": "api-gateway",
                    "operation_name": "POST /checkout",
                    "start_time": now.isoformat(),
                    "duration_ms": 180.0,
                    "status": "ERROR",
                    "is_simulated": True,
                },
                {
                    "trace_id": "1111222233334444",
                    "span_id": "bbbb2222",
                    "parent_span_id": "aaaa1111",
                    "service_name": "payment-service",
                    "operation_name": "charge_card",
                    "start_time": (now + timedelta(milliseconds=20)).isoformat(),
                    "duration_ms": 140.0,
                    "status": "ERROR",
                    "is_simulated": True,
                },
            ]
        },
    )
    assert t_resp.status_code == 200
    assert t_resp.json()["accepted"] == 2

    trace_detail = await client.get(
        "/api/v1/telemetry/traces/1111222233334444", headers=headers
    )
    assert trace_detail.status_code == 200
    td = trace_detail.json()
    assert td["span_count"] == 2
    assert td["error_count"] == 2
    assert td["services"] == ["api-gateway", "payment-service"]

    # Retention purge removes the 200h-old log
    purge = await client.post(
        "/api/v1/telemetry/retention/purge",
        headers=headers,
        params={"retention_hours": 168},
    )
    assert purge.status_code == 200
    assert purge.json()["deleted_logs"] == 1

    # Invalid time range rejected
    bad_range = await client.get(
        "/api/v1/telemetry/logs",
        headers=headers,
        params={
            "start_time": (now + timedelta(hours=1)).isoformat(),
            "end_time": now.isoformat(),
        },
    )
    assert bad_range.status_code == 400
