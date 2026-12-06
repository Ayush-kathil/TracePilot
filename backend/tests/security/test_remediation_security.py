"""Security and failure tests for remediation RBAC, allowlisting, and replay protection."""

from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.db.session import get_session_factory
from app.models.user import Role, User, UserRole
from app.remediation.models import RemediationProposal


async def _register(
    client: AsyncClient, email: str, role_name: str | None = None
) -> dict[str, str]:
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "Sec User", "password": "StrongPassword123!"},
    )
    if role_name:
        factory = get_session_factory()
        async with factory() as session:
            user = (await session.execute(select(User).where(User.email == email))).scalar_one()
            role = (await session.execute(select(Role).where(Role.name == role_name))).scalar_one()
            session.add(UserRole(user_id=user.id, role_id=role.id))
            await session.commit()
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123!"},
    )
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


@pytest.mark.asyncio
async def test_remediation_security_controls(client: AsyncClient) -> None:
    viewer_h = await _register(client, "rem-sec-viewer@tracepilot.local")
    sre_h = await _register(client, "rem-sec-sre@tracepilot.local", "sre")

    # Trigger scenario -> detection -> incident
    await client.post(
        "/api/v1/simulator/scenarios/api_latency_spike/trigger",
        headers=sre_h,
        json={"duration_seconds": 10, "intensity": 1.8},
    )
    await client.post("/api/v1/simulator/stop", headers=sre_h)
    await client.post("/api/v1/detection/run", headers=sre_h)
    inc_id = (await client.get("/api/v1/incidents", headers=sre_h)).json()["items"][0]["id"]

    # 1. Unregistered / arbitrary shell command action rejected
    bad_action = await client.post(
        f"/api/v1/incidents/{inc_id}/remediations",
        headers=sre_h,
        json={"action_name": "bash -c 'rm -rf /'", "target_service": "api-gateway"},
    )
    assert bad_action.status_code == 400

    # 2. Disallowed parameters rejected
    bad_param = await client.post(
        f"/api/v1/incidents/{inc_id}/remediations",
        headers=sre_h,
        json={
            "action_name": "RESTART_SERVICE",
            "target_service": "api-gateway",
            "parameters": {"cmd": "evil"},
        },
    )
    assert bad_param.status_code == 400

    # 3. CRITICAL_INFRA_CHANGE cannot execute even if approved
    crit_prop = await client.post(
        f"/api/v1/incidents/{inc_id}/remediations",
        headers=sre_h,
        json={"action_name": "CRITICAL_INFRA_CHANGE", "target_service": "api-gateway"},
    )
    assert crit_prop.status_code == 201
    crit_id = crit_prop.json()["id"]
    await client.post(f"/api/v1/remediations/{crit_id}/approve", headers=sre_h)
    crit_exec = await client.post(f"/api/v1/remediations/{crit_id}/execute", headers=sre_h)
    assert crit_exec.status_code == 403

    # 4. Create valid proposal -> test viewer RBAC, replay, rejection, expiration
    prop = await client.post(
        f"/api/v1/incidents/{inc_id}/remediations",
        headers=sre_h,
        json={"action_name": "RESTART_SERVICE", "target_service": "api-gateway"},
    )
    prop_id = prop.json()["id"]

    # Viewer cannot approve, reject, execute, or rollback
    assert (
        await client.post(f"/api/v1/remediations/{prop_id}/approve", headers=viewer_h)
    ).status_code == 403
    assert (
        await client.post(f"/api/v1/remediations/{prop_id}/execute", headers=viewer_h)
    ).status_code == 403

    # Approve -> duplicate approval replay rejected (400)
    assert (
        await client.post(f"/api/v1/remediations/{prop_id}/approve", headers=sre_h)
    ).status_code == 200
    assert (
        await client.post(f"/api/v1/remediations/{prop_id}/approve", headers=sre_h)
    ).status_code == 400

    # Idempotent execution returns same execution ID
    ex1 = await client.post(
        f"/api/v1/remediations/{prop_id}/execute",
        headers=sre_h,
        json={"idempotency_key": "same-key-1"},
    )
    ex2 = await client.post(
        f"/api/v1/remediations/{prop_id}/execute",
        headers=sre_h,
        json={"idempotency_key": "same-key-1"},
    )
    assert ex1.status_code == 200 and ex2.status_code == 200
    assert ex1.json()["id"] == ex2.json()["id"]

    # Rejected proposal cannot execute
    prop2 = (
        await client.post(
            f"/api/v1/incidents/{inc_id}/remediations",
            headers=sre_h,
            json={"action_name": "CLEAR_SIMULATED_CACHE", "target_service": "api-gateway"},
        )
    ).json()["id"]
    await client.post(
        f"/api/v1/remediations/{prop2}/reject",
        headers=sre_h,
        json={"reason": "Not needed"},
    )
    assert (
        await client.post(f"/api/v1/remediations/{prop2}/execute", headers=sre_h)
    ).status_code == 403

    # Expired proposal cannot execute
    prop3 = (
        await client.post(
            f"/api/v1/incidents/{inc_id}/remediations",
            headers=sre_h,
            json={"action_name": "CLEAR_SIMULATED_CACHE", "target_service": "api-gateway"},
        )
    ).json()["id"]
    await client.post(f"/api/v1/remediations/{prop3}/approve", headers=sre_h)
    factory = get_session_factory()
    async with factory() as session:
        p3 = (
            await session.execute(
                select(RemediationProposal).where(RemediationProposal.id == prop3)
            )
        ).scalar_one()
        p3.expires_at = datetime.now(UTC) - timedelta(minutes=5)
        await session.commit()
    assert (
        await client.post(f"/api/v1/remediations/{prop3}/execute", headers=sre_h)
    ).status_code == 400
