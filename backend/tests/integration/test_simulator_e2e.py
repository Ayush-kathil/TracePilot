"""End-to-end integration test for the synthetic microservices simulator."""

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.db.session import get_session_factory
from app.models.user import Role, User, UserRole


async def _register_user(client: AsyncClient, email: str, grant_sre: bool) -> dict[str, str]:
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "Sim Tester", "password": "StrongPassword123!"},
    )
    if grant_sre:
        factory = get_session_factory()
        async with factory() as session:
            user = (await session.execute(select(User).where(User.email == email))).scalar_one()
            sre = (await session.execute(select(Role).where(Role.name == "sre"))).scalar_one()
            session.add(UserRole(user_id=user.id, role_id=sre.id))
            await session.commit()
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123!"},
    )
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


@pytest.mark.asyncio
async def test_simulator_end_to_end_pipeline(client: AsyncClient) -> None:
    viewer_headers = await _register_user(client, "sim-viewer@tracepilot.local", False)
    sre_headers = await _register_user(client, "sim-sre@tracepilot.local", True)

    # Viewer can list scenarios but cannot trigger
    scenarios = await client.get("/api/v1/simulator/scenarios", headers=viewer_headers)
    assert scenarios.status_code == 200
    assert len(scenarios.json()) == 6

    forbidden = await client.post(
        "/api/v1/simulator/scenarios/api_latency_spike/trigger",
        headers=viewer_headers,
    )
    assert forbidden.status_code == 403

    # Step 1: Normal baseline tick
    tick = await client.post("/api/v1/simulator/tick", headers=sre_headers)
    assert tick.status_code == 200
    assert tick.json()["logs_accepted"] == 2
    assert tick.json()["spans_accepted"] == 4

    # Step 2: Trigger API latency spike
    trig = await client.post(
        "/api/v1/simulator/scenarios/api_latency_spike/trigger",
        headers=sre_headers,
        json={"duration_seconds": 15, "intensity": 1.5, "seed": 100},
    )
    assert trig.status_code == 200
    assert trig.json()["running"] is True
    assert trig.json()["active_scenario"] == "api_latency_spike"

    # Duplicate trigger must be rejected with 409
    dup = await client.post(
        "/api/v1/simulator/scenarios/http_500_spike/trigger",
        headers=sre_headers,
    )
    assert dup.status_code == 409

    # Verify simulated logs, metrics, and traces were ingested
    logs = await client.get(
        "/api/v1/telemetry/logs",
        headers=sre_headers,
        params={"level": "WARNING", "is_simulated": True},
    )
    assert logs.status_code == 200
    assert logs.json()["total"] >= 1
    assert logs.json()["items"][0]["is_simulated"] is True

    metrics = await client.get(
        "/api/v1/telemetry/metrics",
        headers=sre_headers,
        params={"service_name": "api-gateway", "metric_name": "http_request_duration_ms"},
    )
    assert metrics.status_code == 200
    values = [m["value"] for m in metrics.json()["items"]]
    assert max(values) > 400.0

    traces = await client.get(
        "/api/v1/telemetry/traces",
        headers=sre_headers,
        params={"is_simulated": True},
    )
    assert traces.status_code == 200
    assert traces.json()["total"] >= 1

    # Step 3: Stop scenario and confirm normal traffic resumes
    stop = await client.post("/api/v1/simulator/stop", headers=sre_headers)
    assert stop.status_code == 200
    assert stop.json()["running"] is False

    normal_after = await client.post("/api/v1/simulator/tick", headers=sre_headers)
    assert normal_after.status_code == 200
