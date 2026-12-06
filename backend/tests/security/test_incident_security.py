"""Security tests for incident management RBAC, state validation, and bounds."""

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.db.session import get_session_factory
from app.models.user import Role, User, UserRole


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
async def test_incident_security_rbac_and_validation(client: AsyncClient) -> None:
    viewer_h = await _register(client, "inc-sec-viewer@tracepilot.local")
    sre_h = await _register(client, "inc-sec-sre@tracepilot.local", "sre")

    # Viewer cannot create incidents
    assert (
        await client.post(
            "/api/v1/incidents",
            headers=viewer_h,
            json={"title": "Unauthorized", "service_name": "api-gateway", "severity": "HIGH"},
        )
    ).status_code == 403

    # SRE creates incident
    created = await client.post(
        "/api/v1/incidents",
        headers=sre_h,
        json={"title": "Gateway error spike", "service_name": "api-gateway", "severity": "HIGH"},
    )
    assert created.status_code == 201
    inc_id = created.json()["id"]

    # Viewer cannot acknowledge, add notes, resolve, or close
    assert (
        await client.post(f"/api/v1/incidents/{inc_id}/acknowledge", headers=viewer_h)
    ).status_code == 403
    assert (
        await client.post(
            f"/api/v1/incidents/{inc_id}/notes",
            headers=viewer_h,
            json={"content": "note"},
        )
    ).status_code == 403
    assert (
        await client.post(
            f"/api/v1/incidents/{inc_id}/resolve",
            headers=viewer_h,
            json={"resolution_summary": "done"},
        )
    ).status_code == 403
    assert (
        await client.post(f"/api/v1/incidents/{inc_id}/close", headers=viewer_h)
    ).status_code == 403

    # Invalid severity rejected (422)
    assert (
        await client.post(
            "/api/v1/incidents",
            headers=sre_h,
            json={"title": "Bad sev", "service_name": "api-gateway", "severity": "EXTREME"},
        )
    ).status_code == 422

    # Oversized note rejected (422)
    assert (
        await client.post(
            f"/api/v1/incidents/{inc_id}/notes",
            headers=sre_h,
            json={"content": "X" * 5000},
        )
    ).status_code == 422

    # Non-existent incident returns 404
    assert (
        await client.get("/api/v1/incidents/non-existent-id", headers=sre_h)
    ).status_code == 404
