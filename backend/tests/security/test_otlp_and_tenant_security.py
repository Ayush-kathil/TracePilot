"""Security, isolation, credential lifecycle, and abuse-protection tests for OTLP."""

from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy import update

from app.core.config import get_settings
from app.db.session import get_session_factory
from app.otlp.limiter import otlp_limiter
from app.tenants.models import IntegrationCredential, Organization


async def _register_and_login(client: AsyncClient, email: str, password: str) -> str:
    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": email.split("@")[0], "password": password},
    )
    assert reg.status_code == 201
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200
    return str(login.json()["access_token"])


async def test_multi_tenant_idor_and_credential_lifecycle(client: AsyncClient) -> None:
    token_a = await _register_and_login(client, "tenant_a@example.com", "StrongPass!123")
    token_b = await _register_and_login(client, "tenant_b@example.com", "StrongPass!123")
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # Tenant A creates org, project, and ingestion credential
    org_res = await client.post(
        "/api/v1/organizations", json={"name": "Acme Corp"}, headers=headers_a
    )
    assert org_res.status_code == 201
    org_id = org_res.json()["id"]

    proj_res = await client.post(
        f"/api/v1/organizations/{org_id}/projects",
        json={"name": "Checkout API", "environment": "production", "description": "Core"},
        headers=headers_a,
    )
    assert proj_res.status_code == 201
    project_id = proj_res.json()["id"]

    cred_res = await client.post(
        f"/api/v1/projects/{project_id}/credentials",
        json={"name": "prod-collector", "description": "Primary key", "expires_in_days": 30},
        headers=headers_a,
    )
    assert cred_res.status_code == 201
    cred_data = cred_res.json()
    cred_id = cred_data["id"]
    ingest_token = cred_data["plaintext_token"]
    assert ingest_token.startswith("tp_ing_")

    # Listing credentials must NEVER return plaintext_token
    list_creds = await client.get(
        f"/api/v1/projects/{project_id}/credentials", headers=headers_a
    )
    assert list_creds.status_code == 200
    assert "plaintext_token" not in list_creds.json()[0]
    assert "token_hash" not in list_creds.json()[0]

    # Cross-tenant IDOR: Tenant B cannot access Tenant A's org, project, health, or credentials
    assert (
        await client.get(f"/api/v1/organizations/{org_id}/projects", headers=headers_b)
    ).status_code == 404
    assert (
        await client.get(f"/api/v1/projects/{project_id}", headers=headers_b)
    ).status_code == 404
    assert (
        await client.get(f"/api/v1/projects/{project_id}/health", headers=headers_b)
    ).status_code == 404
    assert (
        await client.get(f"/api/v1/projects/{project_id}/credentials", headers=headers_b)
    ).status_code == 404
    assert (
        await client.get(
            f"/api/v1/telemetry/logs?project_id={project_id}", headers=headers_b
        )
    ).status_code == 404

    # Ingestion token must NEVER grant dashboard access
    assert (
        await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {ingest_token}"})
    ).status_code == 401
    assert (
        await client.get(
            "/api/v1/organizations", headers={"Authorization": f"Bearer {ingest_token}"}
        )
    ).status_code == 401

    # Invalid token rejected
    assert (
        await client.post(
            "/v1/logs",
            content=b"{}",
            headers={"Authorization": "Bearer tp_ing_invalid", "Content-Type": "application/json"},
        )
    ).status_code == 401

    # Rotation revokes old token and issues new token
    rot_res = await client.post(
        f"/api/v1/projects/{project_id}/credentials/{cred_id}/rotate",
        headers=headers_a,
    )
    assert rot_res.status_code == 200
    new_token = rot_res.json()["plaintext_token"]
    new_cred_id = rot_res.json()["id"]
    assert new_token != ingest_token

    # Old rotated token is rejected
    assert (
        await client.post(
            "/v1/logs",
            content=b"{}",
            headers={"Authorization": f"Bearer {ingest_token}", "Content-Type": "application/json"},
        )
    ).status_code == 401

    # New token succeeds
    assert (
        await client.post(
            "/v1/logs",
            content=b"{}",
            headers={"Authorization": f"Bearer {new_token}", "Content-Type": "application/json"},
        )
    ).status_code == 200

    # Expired token rejected
    async with get_session_factory()() as session:
        await session.execute(
            update(IntegrationCredential)
            .where(IntegrationCredential.id == new_cred_id)
            .values(expires_at=datetime.now(UTC) - timedelta(minutes=5))
        )
        await session.commit()
    assert (
        await client.post(
            "/v1/logs",
            content=b"{}",
            headers={"Authorization": f"Bearer {new_token}", "Content-Type": "application/json"},
        )
    ).status_code == 401

    # Revoke test on fresh credential
    cred2 = (
        await client.post(
            f"/api/v1/projects/{project_id}/credentials",
            json={"name": "temp-key"},
            headers=headers_a,
        )
    ).json()
    rev_res = await client.post(
        f"/api/v1/projects/{project_id}/credentials/{cred2['id']}/revoke",
        headers=headers_a,
    )
    assert rev_res.status_code == 200
    assert (
        await client.post(
            "/v1/logs",
            content=b"{}",
            headers={
                "Authorization": f"Bearer {cred2['plaintext_token']}",
                "Content-Type": "application/json",
            },
        )
    ).status_code == 401

    # Security events were recorded
    sec_events = await client.get(
        f"/api/v1/projects/{project_id}/security-events", headers=headers_a
    )
    assert sec_events.status_code == 200
    event_types = {e["event_type"] for e in sec_events.json()}
    assert "revoked_token" in event_types
    assert "expired_token" in event_types


async def test_otlp_payload_limits_rate_limit_quota_tls_and_redaction(
    client: AsyncClient,
) -> None:
    otlp_limiter.clear()
    settings = get_settings()
    orig_max_bytes = settings.max_payload_bytes
    orig_rate = settings.otlp_rate_limit_per_minute
    orig_tls = settings.otlp_require_tls
    orig_proxies = settings.trusted_proxies

    try:
        token = await _register_and_login(client, "sec_otlp@example.com", "StrongPass!123")
        auth = {"Authorization": f"Bearer {token}"}
        org_id = (
            await client.post("/api/v1/organizations", json={"name": "SecOrg"}, headers=auth)
        ).json()["id"]
        project_id = (
            await client.post(
                f"/api/v1/organizations/{org_id}/projects",
                json={"name": "SecProj", "environment": "staging"},
                headers=auth,
            )
        ).json()["id"]
        ingest_key = (
            await client.post(
                f"/api/v1/projects/{project_id}/credentials",
                json={"name": "sec-key"},
                headers=auth,
            )
        ).json()["plaintext_token"]
        ingest_headers = {
            "Authorization": f"Bearer {ingest_key}",
            "Content-Type": "application/json",
        }

        # Secret redaction via OTLP JSON log
        secret_msg = "Failed auth with Bearer supersecrettoken123 and password=mysecret"
        otlp_log_payload = {
            "resourceLogs": [
                {
                    "resource": {
                        "attributes": [
                            {"key": "service.name", "value": {"stringValue": "auth-svc"}}
                        ]
                    },
                    "scopeLogs": [
                        {
                            "logRecords": [
                                {
                                    "severityText": "ERROR",
                                    "body": {"stringValue": secret_msg},
                                }
                            ]
                        }
                    ],
                }
            ]
        }
        res = await client.post("/v1/logs", json=otlp_log_payload, headers=ingest_headers)
        assert res.status_code == 200

        logs_res = await client.get(
            f"/api/v1/telemetry/logs?project_id={project_id}", headers=auth
        )
        assert logs_res.status_code == 200
        items = logs_res.json()["items"]
        assert len(items) == 1
        assert "supersecrettoken123" not in items[0]["message"]
        assert "mysecret" not in items[0]["message"]

        # Malformed OTLP payload -> 400
        bad = await client.post(
            "/v1/traces",
            content=b"not-valid-protobuf",
            headers={
                "Authorization": f"Bearer {ingest_key}",
                "Content-Type": "application/x-protobuf",
            },
        )
        assert bad.status_code == 400

        # Payload size limit -> 413
        settings.max_payload_bytes = 64
        oversized = await client.post(
            "/v1/logs",
            content=b'{"resourceLogs":[]}' + b" " * 100,
            headers=ingest_headers,
        )
        assert oversized.status_code == 413
        settings.max_payload_bytes = orig_max_bytes

        # TLS enforcement -> 403 without trusted proxy, 200 with trusted proxy + x-forwarded-proto
        settings.otlp_require_tls = True
        settings.trusted_proxies = ""
        assert (
            await client.post("/v1/logs", content=b"{}", headers=ingest_headers)
        ).status_code == 403
        assert (
            await client.post(
                "/v1/logs",
                content=b"{}",
                headers={**ingest_headers, "X-Forwarded-Proto": "https"},
            )
        ).status_code == 403
        settings.trusted_proxies = "127.0.0.1,::1"
        assert (
            await client.post(
                "/v1/logs",
                content=b"{}",
                headers={**ingest_headers, "X-Forwarded-Proto": "https"},
            )
        ).status_code == 200
        settings.otlp_require_tls = False
        settings.trusted_proxies = orig_proxies

        # Daily quota enforcement -> 429
        async with get_session_factory()() as session:
            await session.execute(
                update(Organization).where(Organization.id == org_id).values(daily_quota_events=1)
            )
            await session.commit()
        assert (
            await client.post("/v1/logs", content=b"{}", headers=ingest_headers)
        ).status_code == 429

        # Restore quota and test rate limit with a fresh credential -> 429
        async with get_session_factory()() as session:
            await session.execute(
                update(Organization)
                .where(Organization.id == org_id)
                .values(daily_quota_events=100_000)
            )
            await session.commit()
        rl_key = (
            await client.post(
                f"/api/v1/projects/{project_id}/credentials",
                json={"name": "rl-key"},
                headers=auth,
            )
        ).json()["plaintext_token"]
        rl_headers = {"Authorization": f"Bearer {rl_key}", "Content-Type": "application/json"}
        otlp_limiter.clear()
        settings.otlp_rate_limit_per_minute = 2
        assert (await client.post("/v1/logs", content=b"{}", headers=rl_headers)).status_code == 200
        assert (await client.post("/v1/logs", content=b"{}", headers=rl_headers)).status_code == 200
        assert (await client.post("/v1/logs", content=b"{}", headers=rl_headers)).status_code == 429
    finally:
        settings.max_payload_bytes = orig_max_bytes
        settings.otlp_rate_limit_per_minute = orig_rate
        settings.otlp_require_tls = orig_tls
        settings.trusted_proxies = orig_proxies
        otlp_limiter.clear()
