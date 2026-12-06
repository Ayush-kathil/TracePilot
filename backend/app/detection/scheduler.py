"""Bounded in-process background detection scheduler with overlap protection."""

import asyncio
import contextlib

from app.core.logging import get_logger
from app.db.session import get_session_factory
from app.detection.engine import run_detection_cycle

logger = get_logger(__name__)


class DetectionScheduler:
    """Single-instance periodic detection runner (replaceable by a distributed worker)."""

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
                try:
                    factory = get_session_factory()
                    async with factory() as session:
                        await run_detection_cycle(session, trigger="scheduled")
                        await session.commit()
                except Exception:
                    logger.exception("detection_scheduler_cycle_failed")


detection_scheduler = DetectionScheduler()
