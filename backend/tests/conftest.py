"""Shared pytest fixtures for TracePilot backend tests."""

import os
from collections.abc import AsyncGenerator

import pytest
from httpx import ASGITransport, AsyncClient

os.environ["APP_ENV"] = "test"
os.environ["SECRET_KEY"] = "test-secret-key-for-tracepilot-ci-at-least-32-chars"

from app.core.config import get_settings
from app.db.base import Base
from app.db.session import get_engine, reset_db_engine
from app.main import create_app


@pytest.fixture
async def client(tmp_path: object) -> AsyncGenerator[AsyncClient, None]:
    """Provide an isolated AsyncClient backed by a fresh per-test SQLite database."""
    db_file = os.path.join(str(tmp_path), "test_tracepilot.db")
    os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{db_file}"
    get_settings.cache_clear()
    reset_db_engine()

    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    app = create_app()
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            yield ac

    await engine.dispose()
    reset_db_engine()
    get_settings.cache_clear()
