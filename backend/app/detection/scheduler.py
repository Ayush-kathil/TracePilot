"""Bounded background detection scheduler with atomic Redis distributed locking."""

import asyncio
import contextlib
import uuid
from collections.abc import Awaitable
from typing import Any, cast

from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.session import get_session_factory
from app.detection.engine import run_detection_cycle
from app.otlp.limiter import get_redis_client
from app.otlp.metrics import DETECTION_CYCLES_TOTAL

logger = get_logger(__name__)

_RELEASE_LOCK_LUA = """
if redis.call('GET', KEYS[1]) == ARGV[1] then
  return redis.call('DEL', KEYS[1])
end
return 0
"""


class DetectionScheduler:
    """Periodic detection runner with local overlap protection and Redis distributed lease."""

    def __init__(self) -> None:
        self._task: asyncio.Task[None] | None = None
        self._lock = asyncio.Lock()
        self._stop_event = asyncio.Event()

    def start(self, interval_seconds: int) -> None:
        """Start the periodic detection loop if not already running."""
        if self._task is not None and not self._task.done():
            return
        self._stop_event.clear()
        self._task = asyncio.create_task(self._loop(interval_seconds))
        logger.info("detection_scheduler_started", interval_seconds=interval_seconds)

    async def stop(self) -> None:
        """Gracefully stop the background detection loop."""
        self._stop_event.set()
        if self._task is not None and not self._task.done():
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
        self._task = None
        logger.info("detection_scheduler_stopped")

    async def run_once_with_lock(self, lease_seconds: int = 60) -> bool:
        """Execute one detection cycle if distributed lock (when configured) is acquired."""
        settings = get_settings()
        redis_client = get_redis_client()
        lock_key = "tracepilot:detection:cycle_lock"
        owner_token = str(uuid.uuid4())
        acquired_remote = False

        if redis_client is not None:
            try:
                acquired = await redis_client.set(
                    lock_key, owner_token, nx=True, ex=max(lease_seconds, 10)
                )
                if not acquired:
                    logger.debug("detection_scheduler_skipped_remote_lock")
                    return False
                acquired_remote = True
            except Exception as exc:
                logger.warning("detection_scheduler_redis_lock_failed", error=str(exc))
                if settings.app_env == "production":
                    DETECTION_CYCLES_TOTAL.labels(status="skipped_redis_error").inc()
                    return False

        try:
            factory = get_session_factory()
            async with factory() as session:
                await run_detection_cycle(session, trigger="scheduled")
                await session.commit()
            DETECTION_CYCLES_TOTAL.labels(status="success").inc()
            return True
        except Exception:
            DETECTION_CYCLES_TOTAL.labels(status="error").inc()
            logger.exception("detection_scheduler_cycle_failed")
            return False
        finally:
            if acquired_remote and redis_client is not None:
                try:
                    await cast(
                        Awaitable[Any],
                        redis_client.eval(_RELEASE_LOCK_LUA, 1, lock_key, owner_token),
                    )
                except Exception as exc:
                    logger.warning("detection_scheduler_lock_release_failed", error=str(exc))

    async def _loop(self, interval_seconds: int) -> None:
        while not self._stop_event.is_set():
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=interval_seconds)
                break
            except TimeoutError:
                pass

            if self._lock.locked():
                logger.warning("detection_scheduler_skipped_overlap")
                continue

            async with self._lock:
                await self.run_once_with_lock(lease_seconds=max(interval_seconds * 2, 30))


detection_scheduler = DetectionScheduler()
