"""Reproducible benchmark for RAG indexing, semantic search, and investigation workflow."""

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
from app.incidents.models import Incident
from app.investigation.retrieval.service import ingest_knowledge_document, search_knowledge_base
from app.investigation.service import create_investigation
from app.models.service import Service
from app.models.user import User
from app.simulator.generator import generate_tick_telemetry
from app.telemetry.ingestion import ingest_logs, ingest_metrics, ingest_traces


async def run_benchmark() -> None:
    """Measure RAG indexing throughput, search latency, and investigation execution duration."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "inv_bench.db")
        os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{db_path}"
        get_settings.cache_clear()
        reset_db_engine()

        engine = get_engine()
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        factory = get_session_factory()
        async with factory() as session:
            user = User(
                email="bench@tracepilot.local",
                full_name="Bench User",
                hashed_password="x",
            )
            svc = Service(name="api-gateway", environment="simulator")
            session.add_all([user, svc])
            await session.flush()

            # 1. Benchmark RAG indexing (10 documents)
            t_rag = time.perf_counter()
            for i in range(10):
                content = (
                    f"# Runbook {i}\n"
                    + "Payment service 503 error and database connection pool exhaustion. " * 20
                ).encode("utf-8")
                await ingest_knowledge_document(
                    session,
                    filename=f"runbook_{i}.md",
                    raw_bytes=content,
                    service_name="api-gateway",
                    actor=user,
                )
            rag_index_s = time.perf_counter() - t_rag

            # 2. Benchmark RAG search
            t_search = time.perf_counter()
            hits = await search_knowledge_base(
                session, query="database connection pool timeout", top_k=5
            )
            rag_search_ms = (time.perf_counter() - t_search) * 1000.0

            # 3. Ingest 5 simulator ticks and run investigation
            for tick in range(5):
                logs, metrics, spans = generate_tick_telemetry(
                    scenario_name="dependency_failure", tick_index=tick
                )
                await ingest_logs(session, logs)
                await ingest_metrics(session, metrics)
                await ingest_traces(session, spans)

            inc = Incident(
                title="api-gateway: dependency_failure",
                service_id=svc.id,
                service_name="api-gateway",
                signal_name="error_rate",
                severity="CRITICAL",
                status="OPEN",
                dedup_key="api-gateway:error_rate:True",
                is_simulated=True,
            )
            session.add(inc)
            await session.flush()

            t_inv = time.perf_counter()
            inv = await create_investigation(session, incident=inc, actor=user, auto_run=True)
            inv_ms = (time.perf_counter() - t_inv) * 1000.0
            await session.commit()

        await engine.dispose()

        print("=== TracePilot Investigation & RAG Benchmark ===")
        print(f"OS: {platform.system()} {platform.release()} | Python: {platform.python_version()}")
        print(f"RAG indexing (10 docs): {10 / rag_index_s:.1f} docs/s ({rag_index_s * 1000:.1f} ms)")
        print(f"RAG semantic search (top_k=5): {rag_search_ms:.2f} ms ({len(hits)} hits)")
        print(
            f"Investigation workflow (LangGraph deterministic): {inv_ms:.2f} ms | "
            f"steps={inv.step_count} tool_calls={inv.tool_call_count} llm_calls={inv.llm_call_count}"
        )


if __name__ == "__main__":
    asyncio.run(run_benchmark())
