"""End-to-end tests verifying all 6 simulator scenarios produce anomalies and incidents."""

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.db.session import get_session_factory
from app.models.user import Role, User, UserRole

ALL_SCENARIOS = [
    ("api_latency_spike", "http_request_duration_ms"),
    ("http_500_spike", "error_rate"),
    ("memory_spike", "memory_usage_bytes"),
    ("db_connection_exhaustion", "database_connection_count"),
    ("dependency_failure", "error_rate"),
    ("traffic_surge", "http_requests_total"),
]


async def _sre_headers(client: AsyncClient) -> dict[str, str]:
    await client.post(
        "/api/v1/auth/register",
        json={
            "email": "e2e-p3-sre@tracepilot.local",
            "full_name": "E2E SRE",
            "password": "StrongPassword123!",
        },
    )
    factory = get_session_factory()
    async with factory() as session:
        user = (
            await session.execute(select(User).where(User.email == "e2e-p3-sre@tracepilot.local"))
        ).scalar_one()
        sre = (await session.execute(select(Role).where(Role.name == "sre"))).scalar_one()
        session.add(UserRole(user_id=user.id, role_id=sre.id))
        await session.commit()
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "e2e-p3-sre@tracepilot.local", "password": "StrongPassword123!"},
    )
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


@pytest.mark.asyncio
@pytest.mark.parametrize("scenario_name,expected_metric", ALL_SCENARIOS)
async def test_simulator_scenario_triggers_detection_and_incident(
    client: AsyncClient, scenario_name: str, expected_metric: str
) -> None:
    headers = await _sre_headers(client)

    # Trigger scenario -> ingests simulated metrics/logs/traces
    trig = await client.post(
        f"/api/v1/simulator/scenarios/{scenario_name}/trigger",
        headers=headers,
        json={"duration_seconds": 10, "intensity": 1.8, "seed": 77},
    )
    assert trig.status_code == 200

    # Stop immediately after initial tick so test stays fast & deterministic
    await client.post("/api/v1/simulator/stop", headers=headers)

    # Verify include_simulated=False ignores simulated telemetry
    dry_run = await client.post(
        "/api/v1/detection/run",
        headers=headers,
        json={"include_simulated": False},
    )
    assert dry_run.status_code == 200
    assert dry_run.json()["anomalies_created"] == 0

    # Run detection with include_simulated=True
    run = await client.post(
        "/api/v1/detection/run",
        headers=headers,
        json={"include_simulated": True},
    )
    assert run.status_code == 200
    assert run.json()["anomalies_created"] >= 1
    assert run.json()["incidents_affected"] >= 1

    # Verify expected metric anomaly and simulated incident exist
    anoms = await client.get(
        "/api/v1/detections",
        headers=headers,
        params={"metric_name": expected_metric, "is_simulated": True},
    )
    assert anoms.status_code == 200
    assert anoms.json()["total"] >= 1

    incs = await client.get(
        "/api/v1/incidents",
        headers=headers,
        params={"is_simulated": True},
    )
    assert incs.status_code == 200
    assert incs.json()["total"] >= 1
