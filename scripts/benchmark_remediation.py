"""Reproducible benchmark for remediation proposal, approval, execution, and verification."""

import asyncio
import os
import platform
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("SECRET_KEY", "benchmark-secret-key-at-least-32-chars-long")

from app.core.config import get_settings
from app.db.base import Base
from app.db.session import get_engine, get_session_factory, reset_db_engine
from app.incidents.models import Incident, IncidentAnomaly
from app.detection.models import Anomaly
from app.models.service import Service
from app.models.user import Role, User, UserRole
from app.remediation.approval import approve_proposal
from app.remediation.executor import execute_proposal
from app.remediation.planner import generate_remediation_proposal
from app.remediation.verification import verify_recovery


async def run_benchmark() -> None:
    """Measure remediation lifecycle latencies on an isolated SQLite DB."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "rem_bench.db")
        os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{db_path}"
        get_settings.cache_clear()
        reset_db_engine()

        engine = get_engine()
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        factory = get_session_factory()
        async with factory() as session:
            sre_role = Role(name="sre", description="SRE")
            user = User(email="bench-sre@tracepilot.local", full_name="Bench SRE", hashed_password="x")
            svc = Service(name="api-gateway", environment="simulator")
            session.add_all([sre_role, user, svc])
            await session.flush()
            session.add(UserRole(user_id=user.id, role_id=sre_role.id))
            await session.flush()
            await session.refresh(user, ["role_links"])

            anom = Anomaly(
                service_id=svc.id,
                service_name="api-gateway",
                metric_name="http_request_duration_ms",
                detector_type="static_threshold",
                observed_value=750.0,
                expected_value=250.0,
                deviation_magnitude=500.0,
                severity="CRITICAL",
                dedup_key="bench",
                is_simulated=True,
            )
            session.add(anom)
            await session.flush()

            inc = Incident(
                title="Bench Latency Incident",
                service_id=svc.id,
                service_name="api-gateway",
                signal_name="http_request_duration_ms",
                severity="CRITICAL",
                status="OPEN",
                dedup_key="bench",
                is_simulated=True,
            )
            session.add(inc)
            await session.flush()
            session.add(IncidentAnomaly(incident_id=inc.id, anomaly_id=anom.id))
            await session.flush()

            t0 = time.perf_counter()
            prop = await generate_remediation_proposal(
                session, incident=inc, actor_id=user.id, auto_submit=True
            )
            plan_ms = (time.perf_counter() - t0) * 1000.0

            t1 = time.perf_counter()
            await approve_proposal(session, prop, approver=user, reason="Benchmark")
            approve_ms = (time.perf_counter() - t1) * 1000.0

            t2 = time.perf_counter()
            ex = await execute_proposal(session, prop, actor=user)
            exec_ms = (time.perf_counter() - t2) * 1000.0

            t3 = time.perf_counter()
            ver = await verify_recovery(session, proposal=prop, execution=ex, actor=user)
            verify_ms = (time.perf_counter() - t3) * 1000.0
            await session.commit()

        await engine.dispose()

        print("=== TracePilot Remediation Benchmark ===")
        print(f"OS: {platform.system()} {platform.release()} | Python: {platform.python_version()}")
        print(f"Proposal generation: {plan_ms:.2f} ms")
        print(f"Approval processing: {approve_ms:.2f} ms")
        print(f"Simulator execution (+2 telemetry ticks): {exec_ms:.2f} ms")
        print(f"Recovery verification ({ver.status}): {verify_ms:.2f} ms")


if __name__ == "__main__":
    asyncio.run(run_benchmark())
