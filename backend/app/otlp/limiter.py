"""Distributed Redis-backed atomic rate limiting and daily quota enforcement for OTLP."""

import asyncio
import time
from collections import defaultdict, deque
from datetime import UTC, datetime

from redis.asyncio import Redis

from app.core.config import get_settings
from app.core.logging import get_logger
from app.otlp.metrics import OTLP_REDIS_ERRORS_TOTAL

logger = get_logger(__name__)


def reset_redis_client() -> None:
    """Clear cached Redis client (used in tests or connection recovery)."""
    global _redis_client
    _redis_client = None

_redis_client: Redis | None = None


def get_redis_client() -> Redis | None:
    """Return cached async Redis client when REDIS_URL is configured."""
    global _redis_client
    settings = get_settings()
    if not settings.redis_url:
        return None
    if _redis_client is None:
        _redis_client = Redis.from_url(settings.redis_url, decode_responses=True)
    return _redis_client


class RateLimitBackendUnavailableError(RuntimeError):
    """Raised when Redis is required (fail-closed) and unreachable."""


class DistributedOtlpLimiter:
    """Atomic Redis rate limiter & daily quota tracker with explicit dev/test fallback."""

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._daily_usage: dict[str, int] = defaultdict(int)

    def clear(self) -> None:
        """Reset in-memory state (used in tests)."""
        self._buckets.clear()
        self._daily_usage.clear()

    async def allow_rate(self, scope_key: str, limit_per_minute: int) -> bool:
        """Enforce atomic per-minute rate limit via Redis or locked in-memory fallback."""
        settings = get_settings()
        client = get_redis_client()
        if client is not None:
            minute_bucket = int(time.time() // 60)
            redis_key = f"tp:rl:{scope_key}:{minute_bucket}"
            try:
                count = await client.incr(redis_key)
                if count == 1:
                    await client.expire(redis_key, 120)
                return int(count) <= limit_per_minute
            except Exception as exc:
                OTLP_REDIS_ERRORS_TOTAL.inc()
                logger.warning("otlp_redis_rate_limit_error", error=str(exc))
                if not settings.otlp_rate_limit_fail_open and settings.app_env == "production":
                    raise RateLimitBackendUnavailableError(
                        "Rate limit backend unavailable"
                    ) from exc

        async with self._lock:
            now = time.monotonic()
            cutoff = now - 60.0
            bucket = self._buckets[scope_key]
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= limit_per_minute:
                return False
            bucket.append(now)
            return True

    async def check_and_reserve_quota(
        self, org_id: str, count: int, daily_quota: int, baseline_used: int = 0
    ) -> bool:
        """Atomically reserve `count` events against the organization's daily quota."""
        if count <= 0:
            return True
        settings = get_settings()
        day_str = datetime.now(UTC).strftime("%Y-%m-%d")
        client = get_redis_client()
        if client is not None:
            redis_key = f"tp:quota:{org_id}:{day_str}"
            try:
                # Seed key with DB baseline if absent, then atomically increment
                await client.set(redis_key, baseline_used, ex=90_000, nx=True)
                new_total = int(await client.incrby(redis_key, count))
                if new_total > daily_quota:
                    await client.decrby(redis_key, count)
                    return False
                return True
            except Exception as exc:
                OTLP_REDIS_ERRORS_TOTAL.inc()
                logger.warning("otlp_redis_quota_error", error=str(exc))
                if not settings.otlp_rate_limit_fail_open and settings.app_env == "production":
                    raise RateLimitBackendUnavailableError("Quota backend unavailable") from exc

        async with self._lock:
            mem_key = f"{org_id}:{day_str}"
            current = max(self._daily_usage[mem_key], baseline_used)
            if current + count > daily_quota:
                self._daily_usage[mem_key] = current
                return False
            self._daily_usage[mem_key] = current + count
            return True

    async def refund_quota(self, org_id: str, count: int) -> None:
        """Refund unused/rejected quota reservation after ingestion finishes."""
        if count <= 0:
            return
        day_str = datetime.now(UTC).strftime("%Y-%m-%d")
        client = get_redis_client()
        if client is not None:
            redis_key = f"tp:quota:{org_id}:{day_str}"
            try:
                await client.decrby(redis_key, count)
                return
            except Exception as exc:
                logger.warning("otlp_redis_quota_refund_failed", error=str(exc))
        async with self._lock:
            mem_key = f"{org_id}:{day_str}"
            self._daily_usage[mem_key] = max(0, self._daily_usage[mem_key] - count)


otlp_limiter = DistributedOtlpLimiter()
