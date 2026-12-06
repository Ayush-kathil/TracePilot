"""Integration tests for detection engine, correlation, incident lifecycle, and RBAC."""

from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.db.session import get_session_factory
from app.models.user import Role, User, UserRole


async def _setup_users(client: AsyncClient) -> tuple[dict[str, str], dict[str, str], str]:
    await client.post(
        "/api/v1/auth/register",
        json={
            "email": "p3-viewer@tracepilot.local",
            "full_name": "Viewer",
            "password": "StrongPassword123!",
        },
    )
    await client.post(
        "/api/v1/auth/register",
        json={
            "email": "p3-sre@tracepilot.local",
            "full_name": "SRE",
            "password": "StrongPassword123!",
        },
    )
    factory = get_session_factory()
    async with factory() as session:
        sre_user = (
            await session.execute(select(User).where(User.email == "p3-sre@tracepilot.local"))
        ).scalar_one()
        sre_role = (await session.execute(select(Role).where(Role.name == "sre"))).scalar_one()
        session.add(UserRole(user_id=sre_user.id, role_id=sre_role.id))
        await session.commit()
        sre_id = sre_user.id

    v_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "p3-viewer@tracepilot.local", "password": "StrongPassword123!"},
    )
    s_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "p3-sre@tracepilot.local", "password": "StrongPassword123!"},
    )
    return (
        {"Authorization": f"Bearer {v_login.json()['access_token']}"},
        {"Authorization": f"Bearer {s_login.json()['access_token']}"},
        sre_id,
    )


@pytest.mark.asyncio
async def test_detection_to_incident_lifecycle_and_reopen(client: AsyncClient) -> None:
    viewer_h, sre_h, sre_id = await _setup_users(client)

    # Rules seeded on startup
    rules_resp = await client.get("/api/v1/detection/rules", headers=viewer_h)
    assert rules_resp.status_code == 200
    rules = rules_resp.json()
    assert len(rules) >= 6

    # Viewer cannot update rules or run detection
    assert (
        await client.post("/api/v1/detection/run", headers=viewer_h)
    ).status_code == 403

    latency_rule = next(r for r in rules if r["name"] == "latency-static-threshold")
    # Set cooldown=0 for deterministic reopen testing
    upd = await client.put(
        f"/api/v1/detection/rules/{latency_rule['id']}",
        headers=sre_h,
        json={"cooldown_seconds": 0},
    )
    assert upd.status_code == 200
    assert upd.json()["cooldown_seconds"] == 0

    # Ingest high latency metric -> run detection -> creates anomaly + OPEN incident
    now = datetime.now(UTC)
    await client.post(
        "/api/v1/telemetry/metrics",
        headers=sre_h,
        json={
            "records": [
                {
                    "metric_name": "http_request_duration_ms",
                    "service_name": "api-gateway",
                    "timestamp": now.isoformat(),
                    "value": 850.0,
                    "metric_type": "histogram",
                    "unit": "ms",
                    "is_simulated": True,
                }
            ]
        },
    )

    run1 = await client.post("/api/v1/detection/run", headers=sre_h)
    assert run1.status_code == 200
    assert run1.json()["anomalies_created"] >= 1
    assert run1.json()["incidents_affected"] >= 1

    # Verify incident created & correlated
    incs = await client.get("/api/v1/incidents", headers=sre_h)
    assert incs.status_code == 200
    assert incs.json()["total"] == 1
    inc_id = incs.json()["items"][0]["id"]
    assert incs.json()["items"][0]["status"] == "OPEN"

    # Run detection again -> correlates to SAME incident (no duplicate incident!)
    run2 = await client.post("/api/v1/detection/run", headers=sre_h)
    assert run2.status_code == 200
    incs_after = await client.get("/api/v1/incidents", headers=sre_h)
    assert incs_after.json()["total"] == 1

    # Lifecycle: acknowledge -> assign -> add note -> resolve
    ack = await client.post(f"/api/v1/incidents/{inc_id}/acknowledge", headers=sre_h)
    assert ack.status_code == 200
    assert ack.json()["status"] == "ACKNOWLEDGED"

    assign = await client.post(
        f"/api/v1/incidents/{inc_id}/assign",
        headers=sre_h,
        json={"user_id": sre_id},
    )
    assert assign.status_code == 200
    assert assign.json()["assigned_to_id"] == sre_id

    note = await client.post(
        f"/api/v1/incidents/{inc_id}/notes",
        headers=sre_h,
        json={"content": "Investigating downstream latency spike on api-gateway."},
    )
    assert note.status_code == 201

    res = await client.post(
        f"/api/v1/incidents/{inc_id}/resolve",
        headers=sre_h,
        json={"resolution_summary": "Scaled upstream pool and latency normalized."},
    )
    assert res.status_code == 200
    assert res.json()["status"] == "RESOLVED"

    # New anomaly on same service+signal while RESOLVED -> reopens incident!
    await client.post(
        "/api/v1/telemetry/metrics",
        headers=sre_h,
        json={
            "records": [
                {
                    "metric_name": "http_request_duration_ms",
                    "service_name": "api-gateway",
                    "timestamp": (now + timedelta(seconds=5)).isoformat(),
                    "value": 920.0,
                    "metric_type": "histogram",
                    "unit": "ms",
                    "is_simulated": True,
                }
            ]
        },
    )
    await client.post("/api/v1/detection/run", headers=sre_h)
    reopened = await client.get(f"/api/v1/incidents/{inc_id}", headers=sre_h)
    assert reopened.status_code == 200
    assert reopened.json()["status"] == "OPEN"
    event_types = [e["event_type"] for e in reopened.json()["events"]]
    assert "incident_reopened" in event_types

    # Close incident -> further invalid transition to OPEN must fail (400)
    closed = await client.post(f"/api/v1/incidents/{inc_id}/close", headers=sre_h)
    assert closed.status_code == 200
    assert closed.json()["status"] == "CLOSED"

    bad_trans = await client.patch(
        f"/api/v1/incidents/{inc_id}/status",
        headers=sre_h,
        json={"status": "OPEN"},
    )
    assert bad_trans.status_code == 400

    # Overview stats endpoint
    overview = await client.get("/api/v1/incidents/overview", headers=viewer_h)
    assert overview.status_code == 200
    assert overview.json()["closed_count"] == 1
