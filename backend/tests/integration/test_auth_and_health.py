"""Integration tests for health, authentication, and RBAC enforcement."""

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.db.session import get_session_factory
from app.models.user import Role, User, UserRole


@pytest.mark.asyncio
async def test_health_and_metrics_endpoints(client: AsyncClient) -> None:
    resp = await client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["database"] == "ok"

    metrics_resp = await client.get("/metrics")
    assert metrics_resp.status_code == 200
    assert "python_info" in metrics_resp.text


@pytest.mark.asyncio
async def test_register_login_refresh_and_rbac(client: AsyncClient) -> None:
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "viewer@tracepilot.local",
            "full_name": "Viewer User",
            "password": "StrongPassword123!",
        },
    )
    assert reg.status_code == 201
    user_data = reg.json()
    assert user_data["roles"] == ["viewer"]

    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "viewer@tracepilot.local", "password": "StrongPassword123!"},
    )
    assert login.status_code == 200
    tokens = login.json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    me = await client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == "viewer@tracepilot.local"

    # Viewer can list services but cannot create services (RBAC)
    list_resp = await client.get("/api/v1/services", headers=headers)
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 0

    forbidden = await client.post(
        "/api/v1/services",
        headers=headers,
        json={"name": "checkout-api"},
    )
    assert forbidden.status_code == 403

    # Refresh token flow
    refresh = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert refresh.status_code == 200
    assert "access_token" in refresh.json()

    # Grant SRE role and verify service creation succeeds
    factory = get_session_factory()
    async with factory() as session:
        user = (
            await session.execute(
                select(User).where(User.email == "viewer@tracepilot.local")
            )
        ).scalar_one()
        sre_role = (
            await session.execute(select(Role).where(Role.name == "sre"))
        ).scalar_one()
        session.add(UserRole(user_id=user.id, role_id=sre_role.id))
        await session.commit()

    created = await client.post(
        "/api/v1/services",
        headers=headers,
        json={"name": "checkout-api", "environment": "production", "tier": "tier-1"},
    )
    assert created.status_code == 201
    assert created.json()["name"] == "checkout-api"
