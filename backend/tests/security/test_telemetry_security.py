"""Security tests for telemetry ingestion, query validation, and simulator RBAC."""

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.core.config import get_settings
from app.db.session import get_session_factory
from app.models.user import Role, User, UserRole


async def _register(
    client: AsyncClient, email: str, role_name: str | None = None
) -> dict[str, str]:
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "Sec Tester", "password": "StrongPassword123!"},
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
async def test_security_limits_and_injection_resistance(client: AsyncClient) -> None:
    viewer_headers = await _register(client, "sec-viewer@tracepilot.local")
    sre_headers = await _register(client, "sec-sre@tracepilot.local", "sre")

    # 1. Viewer cannot ingest telemetry or purge retention
    forbid_ingest = await client.post(
        "/api/v1/telemetry/logs",
        headers=viewer_headers,
        json={"records": [{"message": "test", "service_name": "api-gateway"}]},
    )
    assert forbid_ingest.status_code == 403

    forbid_purge = await client.post(
        "/api/v1/telemetry/retention/purge",
        headers=viewer_headers,
    )
    assert forbid_purge.status_code == 403

    # 2. Excessive batch size rejected
    max_batch = get_settings().max_ingest_batch_size
    oversized_batch = [
        {"message": f"msg-{i}", "service_name": "api-gateway"} for i in range(max_batch + 1)
    ]
    batch_resp = await client.post(
        "/api/v1/telemetry/logs",
        headers=sre_headers,
        json={"records": oversized_batch},
    )
    assert batch_resp.status_code == 400

    # 3. Oversized payload (> MAX_PAYLOAD_BYTES) rejected with 413
    huge_msg = "A" * (get_settings().max_payload_bytes + 100)
    huge_resp = await client.post(
        "/api/v1/telemetry/logs",
        headers=sre_headers,
        json={"records": [{"message": huge_msg, "service_name": "api-gateway"}]},
    )
    assert huge_resp.status_code == 413

    # 4. Invalid service identifier rejected at record level
    bad_svc = await client.post(
        "/api/v1/telemetry/logs",
        headers=sre_headers,
        json={"records": [{"message": "ok", "service_name": "../../etc/passwd"}]},
    )
    assert bad_svc.status_code == 200
    assert bad_svc.json()["rejected"] == 1
    assert bad_svc.json()["accepted"] == 0

    # 5. SQL injection attempt in search parameter is safely parameterized
    sqli = await client.get(
        "/api/v1/telemetry/logs",
        headers=sre_headers,
        params={"search": "'; DROP TABLE telemetry_events; --"},
    )
    assert sqli.status_code == 200
    assert sqli.json()["total"] == 0

    # 6. Invalid query limit rejected
    bad_limit = await client.get(
        "/api/v1/telemetry/logs",
        headers=sre_headers,
        params={"limit": 10000},
    )
    assert bad_limit.status_code == 422
