"""Distributed Redis-backed atomic rate limiting and daily quota enforcement for OTLP."""

import asyncio
import time
from collections import defaultdict, deque
from collections.abc import Awaitable
from datetime import UTC, datetime
from typing import Any, cast

from redis.asyncio import Redis

from app.core.config import get_settings
from app.core.logging import get_logger
from app.otlp.metrics import OTLP_REDIS_ERRORS_TOTAL

logger = get_logger(__name__)

_redis_client: Redis | None = None
_redis_loop: asyncio.AbstractEventLoop | None = None

# Atomic rate-limit Lua: INCR key and guarantee EXPIRE on first hit
_RATE_LIMIT_LUA = """
local current = redis.call('INCR', KEYS[1])
if current == 1 then
  redis.call('EXPIRE', KEYS[1], tonumber(ARGV[1]))
elseif redis.call('TTL', KEYS[1]) == -1 then
  redis.call('EXPIRE', KEYS[1], tonumber(ARGV[1]))
end
return current
"""

# Atomic quota reservation Lua: seed baseline if absent, check quota, increment atomically
_QUOTA_RESERVE_LUA = """
local key = KEYS[1]
local baseline = tonumber(ARGV[1])
local count = tonumber(ARGV[2])
local quota = tonumber(ARGV[3])
local ttl = tonumber(ARGV[4])
if redis.call('EXISTS', key) == 0 then
  redis.call('SET', key, baseline, 'EX', ttl)
end
local current = tonumber(redis.call('GET', key) or '0')
if current + count > quota then
  return -1
end
local updated = redis.call('INCRBY', key, count)
if redis.call('TTL', key) == -1 then
  redis.call('EXPIRE', key, ttl)
end
return updated
"""

# Atomic quota refund Lua: decrement without going below 0
_QUOTA_REFUND_LUA = """
local key = KEYS[1]
local count = tonumber(ARGV[1])
if redis.call('EXISTS', key) == 0 then
  return 0
end
local current = tonumber(redis.call('GET', key) or '0')
local new_val = current - count
if new_val < 0 then
  new_val = 0
end
redis.call('SET', key, new_val, 'KEEPTTL')
return new_val
"""


def get_redis_client() -> Redis | None:
    """Return async Redis client bound to the current running event loop."""
    global _redis_client, _redis_loop
    settings = get_settings()
    if not settings.redis_url:
        return None
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None
    if _redis_client is None or _redis_loop is not loop:
        _redis_client = Redis.from_url(settings.redis_url, decode_responses=True)
        _redis_loop = loop
    return _redis_client


def reset_redis_client() -> None:
    """Clear cached Redis client (used in tests or connection recovery)."""
    global _redis_client, _redis_loop
    _redis_client = None
    _redis_loop = None


class RateLimitBackendUnavailableError(RuntimeError):
    """Raised when Redis is required (fail-closed) and unreachable."""


class DistributedOtlpLimiter:
    """Atomic Redis Lua rate limiter & daily quota tracker with explicit dev/test fallback."""

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._daily_usage: dict[str, int] = defaultdict(int)

    def clear(self) -> None:
        """Reset in-memory state (used in tests)."""
        self._buckets.clear()
        self._daily_usage.clear()

    async def allow_rate(self, scope_key: str, limit_per_minute: int) -> bool:
        """Enforce atomic per-minute rate limit via Redis Lua script or dev fallback."""
        settings = get_settings()
        client = get_redis_client()
        if client is not None:
            minute_bucket = int(time.time() // 60)
            redis_key = f"tp:rl:{scope_key}:{minute_bucket}"
            try:
                raw = await cast(
                    Awaitable[Any], client.eval(_RATE_LIMIT_LUA, 1, redis_key, "120")
                )
                return int(raw) <= limit_per_minute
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
                res = int(
                    await cast(
                        Awaitable[Any],
                        client.eval(
                            _QUOTA_RESERVE_LUA,
                            1,
                            redis_key,
                            str(baseline_used),
                            str(count),
                            str(daily_quota),
                            "90000",
                        ),
                    )
                )
                return res >= 0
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
        """Refund unused/rejected quota reservation cleanly without cross-store drift."""
        if count <= 0:
            return
        day_str = datetime.now(UTC).strftime("%Y-%m-%d")
        client = get_redis_client()
        if client is not None:
            redis_key = f"tp:quota:{org_id}:{day_str}"
            try:
                await cast(Awaitable[Any], client.eval(_QUOTA_REFUND_LUA, 1, redis_key, str(count)))
            except Exception as exc:
                OTLP_REDIS_ERRORS_TOTAL.inc()
                logger.warning("otlp_redis_quota_refund_failed", error=str(exc))
            return

        async with self._lock:
            mem_key = f"{org_id}:{day_str}"
            self._daily_usage[mem_key] = max(0, self._daily_usage[mem_key] - count)


otlp_limiter = DistributedOtlpLimiter()
