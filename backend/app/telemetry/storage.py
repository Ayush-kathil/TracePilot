"""Modular telemetry storage interface and SQLAlchemy implementation."""

from typing import Protocol

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.service import Service
from app.telemetry.models import MetricPoint, TelemetryEvent, TraceSpan


class TelemetryStore(Protocol):
    """Abstract storage interface so Loki/Tempo backends can be plugged in later."""

    async def resolve_service_ids(
        self,
        names: set[str],
        environment: str = "production",
        organization_id: str | None = None,
        project_id: str | None = None,
    ) -> dict[str, str]: ...

    async def save_logs(self, records: list[TelemetryEvent]) -> None: ...

    async def save_metrics(self, records: list[MetricPoint]) -> None: ...

    async def save_spans(self, records: list[TraceSpan]) -> None: ...


class SQLTelemetryStore:
    """PostgreSQL/SQLite telemetry storage implementation using SQLAlchemy async."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def resolve_service_ids(
        self,
        names: set[str],
        environment: str = "production",
        organization_id: str | None = None,
        project_id: str | None = None,
    ) -> dict[str, str]:
        """Resolve service names to IDs, auto-registering unknown services safely."""
        if not names:
            return {}
        stmt = select(Service).where(Service.name.in_(names))
        if project_id is not None:
            stmt = stmt.where(Service.project_id == project_id)
        else:
            stmt = stmt.where(Service.project_id.is_(None))

        result = await self.db.execute(stmt)
        mapping = {svc.name: svc.id for svc in result.scalars().all()}

        for name in sorted(names):
            if name not in mapping:
                try:
                    async with self.db.begin_nested():
                        svc = Service(
                            organization_id=organization_id,
                            project_id=project_id,
                            name=name,
                            environment=environment,
                            owner_team="auto-discovered",
                            tier="tier-2",
                            health_status="healthy",
                            description="Auto-registered via telemetry ingestion",
                        )
                        self.db.add(svc)
                        await self.db.flush()
                        mapping[name] = svc.id
                except IntegrityError:
                    retry_stmt = select(Service).where(Service.name == name)
                    if project_id is not None:
                        retry_stmt = retry_stmt.where(Service.project_id == project_id)
                    else:
                        retry_stmt = retry_stmt.where(Service.project_id.is_(None))
                    existing = (await self.db.execute(retry_stmt)).scalar_one()
                    mapping[name] = existing.id

        return mapping

    async def save_logs(self, records: list[TelemetryEvent]) -> None:
        """Persist a validated batch of log events."""
        if not records:
            return
        self.db.add_all(records)
        await self.db.flush()

    async def save_metrics(self, records: list[MetricPoint]) -> None:
        """Persist a validated batch of metric observations."""
        if not records:
            return
        self.db.add_all(records)
        await self.db.flush()

    async def save_spans(self, records: list[TraceSpan]) -> None:
        """Persist a validated batch of trace spans."""
        if not records:
            return
        self.db.add_all(records)
        await self.db.flush()
