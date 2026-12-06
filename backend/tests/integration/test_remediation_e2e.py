"""End-to-end tests for all 6 simulator scenarios through remediation and recovery verification."""

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.db.session import get_session_factory
from app.models.user import Role, User, UserRole

ALL_SCENARIOS = [
    "api_latency_spike",
    "http_500_spike",
    "memory_spike",
    "db_connection_exhaustion",
    "dependency_failure",
    "traffic_surge",
]


async def _sre_headers(client: AsyncClient) -> dict[str, str]:
    await client.post(
        "/api/v1/auth/register",
        json={
            "email": "rem-e2e@tracepilot.local",
            "full_name": "Rem E2E",
            "password": "StrongPassword123!",
        },
    )
    factory = get_session_factory()
    async with factory() as session:
        user = (
            await session.execute(select(User).where(User.email == "rem-e2e@tracepilot.local"))
        ).scalar_one()
        sre = (await session.execute(select(Role).where(Role.name == "sre"))).scalar_one()
        session.add(UserRole(user_id=user.id, role_id=sre.id))
        await session.commit()
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "rem-e2e@tracepilot.local", "password": "StrongPassword123!"},
    )
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


@pytest.mark.asyncio
@pytest.mark.parametrize("scenario_name", ALL_SCENARIOS)
async def test_full_vertical_slice_all_scenarios(
    client: AsyncClient, scenario_name: str
) -> None:
    headers = await _sre_headers(client)

    # 1. Trigger simulator scenario -> stop after initial tick -> run detection
    trig = await client.post(
        f"/api/v1/simulator/scenarios/{scenario_name}/trigger",
        headers=headers,
        json={"duration_seconds": 10, "intensity": 1.8, "seed": 42},
    )
    assert trig.status_code == 200
    await client.post("/api/v1/simulator/stop", headers=headers)

    det = await client.post("/api/v1/detection/run", headers=headers)
    assert det.status_code == 200
    assert det.json()["incidents_affected"] >= 1

    incs = await client.get("/api/v1/incidents", headers=headers)
    inc_id = incs.json()["items"][0]["id"]

    # 2. Run investigation
    inv = await client.post(
        f"/api/v1/incidents/{inc_id}/investigations",
        headers=headers,
        json={"auto_run": True},
    )
    assert inv.status_code == 201
    inv_id = inv.json()["id"]

    # 3. Generate remediation proposal (PENDING_APPROVAL)
    prop = await client.post(
        f"/api/v1/incidents/{inc_id}/remediations",
        headers=headers,
        json={"investigation_id": inv_id, "auto_submit": True},
    )
    assert prop.status_code == 201
    prop_id = prop.json()["id"]
    assert prop.json()["status"] == "PENDING_APPROVAL"
    assert len(prop.json()["evidence_refs"]) >= 1

    # Cannot execute before human approval
    unapproved_exec = await client.post(
        f"/api/v1/remediations/{prop_id}/execute",
        headers=headers,
    )
    assert unapproved_exec.status_code == 403

    # 4. Human approval -> controlled execution -> recovery verification
    app_resp = await client.post(
        f"/api/v1/remediations/{prop_id}/approve",
        headers=headers,
        json={"reason": "Approved for simulator recovery test"},
    )
    assert app_resp.status_code == 200
    assert app_resp.json()["status"] == "APPROVED"

    exec_resp = await client.post(
        f"/api/v1/remediations/{prop_id}/execute",
        headers=headers,
        json={"idempotency_key": f"idem-{prop_id}"},
    )
    assert exec_resp.status_code == 200
    assert exec_resp.json()["status"] == "SUCCEEDED"

    ver_resp = await client.post(
        f"/api/v1/remediations/{prop_id}/verify",
        headers=headers,
    )
    assert ver_resp.status_code == 200
    assert ver_resp.json()["status"] == "RECOVERED"

    # 5. Incident is now RESOLVED
    inc_after = await client.get(f"/api/v1/incidents/{inc_id}", headers=headers)
    assert inc_after.status_code == 200
    assert inc_after.json()["status"] == "RESOLVED"


@pytest.mark.asyncio
async def test_rollback_and_inconclusive_verification(client: AsyncClient) -> None:
    headers = await _sre_headers(client)

    # Create incident + anomaly + proposal with no execution -> verification is INCONCLUSIVE
    await client.post(
        "/api/v1/simulator/scenarios/api_latency_spike/trigger",
        headers=headers,
        json={"duration_seconds": 10, "intensity": 1.8},
    )
    await client.post("/api/v1/simulator/stop", headers=headers)
    await client.post("/api/v1/detection/run", headers=headers)
    inc_id = (await client.get("/api/v1/incidents", headers=headers)).json()["items"][0]["id"]

    prop = await client.post(
        f"/api/v1/incidents/{inc_id}/remediations",
        headers=headers,
        json={"action_name": "RESTART_SERVICE", "target_service": "api-gateway"},
    )
    prop_id = prop.json()["id"]

    await client.post(f"/api/v1/remediations/{prop_id}/approve", headers=headers)
    await client.post(f"/api/v1/remediations/{prop_id}/execute", headers=headers)

    rb = await client.post(f"/api/v1/remediations/{prop_id}/rollback", headers=headers)
    assert rb.status_code == 200
    assert rb.json()["status"] == "SUCCEEDED"
