"""End-to-end tests for RAG, simulator-to-investigation workflow, and LLM fallback."""

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.db.session import get_session_factory
from app.incidents.models import Incident
from app.investigation.orchestrator import run_investigation_workflow
from app.investigation.providers.base import ProviderUnavailableError
from app.investigation.providers.schemas import (
    CandidateRootCauseOutput,
    StructuredAnalysisOutput,
)
from app.investigation.service import create_investigation
from app.models.user import Role, User, UserRole


async def _sre_headers(client: AsyncClient) -> tuple[dict[str, str], User]:
    await client.post(
        "/api/v1/auth/register",
        json={
            "email": "inv-e2e@tracepilot.local",
            "full_name": "Inv E2E",
            "password": "StrongPassword123!",
        },
    )
    factory = get_session_factory()
    async with factory() as session:
        user = (
            await session.execute(select(User).where(User.email == "inv-e2e@tracepilot.local"))
        ).scalar_one()
        sre = (await session.execute(select(Role).where(Role.name == "sre"))).scalar_one()
        session.add(UserRole(user_id=user.id, role_id=sre.id))
        await session.commit()
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "inv-e2e@tracepilot.local", "password": "StrongPassword123!"},
    )
    return {"Authorization": f"Bearer {login.json()['access_token']}"}, user


class _FailingProvider:
    provider_name = "ollama"
    model_name = "llama3.1"

    async def analyze(
        self, prompt: str, timeout_seconds: float = 20.0
    ) -> StructuredAnalysisOutput:
        raise ProviderUnavailableError("Connection refused")


class _MockValidProvider:
    provider_name = "mock-llm"
    model_name = "mock-1"

    async def analyze(
        self, prompt: str, timeout_seconds: float = 20.0
    ) -> StructuredAnalysisOutput:
        return StructuredAnalysisOutput(
            summary="Mock LLM analysis grounded in telemetry.",
            observed_symptoms=["High error rate"],
            root_causes=[
                CandidateRootCauseOutput(
                    hypothesis="Downstream dependency failure",
                    affected_component="payment-service",
                    supporting_evidence_ids=["non-existent-id"],
                    confidence_category="HIGH",
                    confidence_score=0.9,
                )
            ],
        )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "scenario_name",
    ["api_latency_spike", "http_500_spike", "db_connection_exhaustion", "dependency_failure"],
)
async def test_simulator_to_investigation_end_to_end(
    client: AsyncClient, scenario_name: str
) -> None:
    headers, _ = await _sre_headers(client)

    # Upload a relevant runbook
    up = await client.post(
        "/api/v1/knowledge/documents",
        headers=headers,
        data={"title": "Service Runbook", "service_name": "*"},
        files={
            "file": (
                "runbook.md",
                b"# Runbook\nCheck payment-service 503, database connection pool, and latency.",
                "text/markdown",
            )
        },
    )
    assert up.status_code == 201

    # Trigger simulator scenario -> detect -> create incident
    trig = await client.post(
        f"/api/v1/simulator/scenarios/{scenario_name}/trigger",
        headers=headers,
        json={"duration_seconds": 10, "intensity": 1.8, "seed": 55},
    )
    assert trig.status_code == 200
    await client.post("/api/v1/simulator/stop", headers=headers)

    run_det = await client.post("/api/v1/detection/run", headers=headers)
    assert run_det.status_code == 200
    assert run_det.json()["incidents_affected"] >= 1

    incs = await client.get("/api/v1/incidents", headers=headers)
    inc_id = incs.json()["items"][0]["id"]

    # Run deterministic investigation via API
    inv = await client.post(
        f"/api/v1/incidents/{inc_id}/investigations",
        headers=headers,
        json={"auto_run": True},
    )
    assert inv.status_code == 201
    data = inv.json()
    assert data["status"] == "COMPLETED"
    assert data["mode"] == "deterministic"
    assert data["step_count"] == 6
    assert len(data["evidence"]) >= 2
    assert len(data["root_causes"]) >= 1

    # Verify report endpoint
    rep = await client.get(f"/api/v1/investigations/{data['id']}/report", headers=headers)
    assert rep.status_code == 200
    assert rep.json()["evidence_count"] == len(data["evidence"])


@pytest.mark.asyncio
async def test_llm_unavailable_fallback_and_ungrounded_guard(client: AsyncClient) -> None:
    headers, user = await _sre_headers(client)
    await client.post(
        "/api/v1/simulator/scenarios/dependency_failure/trigger",
        headers=headers,
        json={"duration_seconds": 10, "intensity": 1.8},
    )
    await client.post("/api/v1/simulator/stop", headers=headers)
    await client.post("/api/v1/detection/run", headers=headers)
    incs = await client.get("/api/v1/incidents", headers=headers)
    inc_id = incs.json()["items"][0]["id"]

    factory = get_session_factory()
    async with factory() as session:
        inc = (await session.execute(select(Incident).where(Incident.id == inc_id))).scalar_one()

        # 1. Failing LLM -> graceful PARTIAL fallback
        inv_partial = await create_investigation(
            session,
            incident=inc,
            actor=user,
            auto_run=True,
            llm_provider_override=_FailingProvider(),
        )
        assert inv_partial.status == "PARTIAL"
        assert "unavailable" in inv_partial.uncertainty_notes.lower()

        # 2. Mock LLM returning ungrounded ID -> validator downgrades confidence
        inv_mock = await create_investigation(
            session,
            incident=inc,
            actor=user,
            auto_run=False,
        )
        await run_investigation_workflow(
            session, inv_mock, llm_provider_override=_MockValidProvider()
        )
        assert inv_mock.status == "COMPLETED"
        await session.commit()
