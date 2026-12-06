"""Tests for Redis Lua limiter, quota reservation/refund, and distributed scheduler lock."""

from typing import Any

import pytest

from app.core.config import get_settings
from app.detection.scheduler import DetectionScheduler
from app.otlp import limiter as limiter_mod
from app.otlp.limiter import DistributedOtlpLimiter, RateLimitBackendUnavailableError


class _FakeRedis:
    """Minimal in-memory Redis mock supporting set(nx, ex) and Lua eval behaviors."""

    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail
        self.kv: dict[str, Any] = {}

    async def set(self, key: str, val: Any, nx: bool = False, ex: int | None = None) -> bool:
        if self.fail:
            raise ConnectionError("Redis unreachable")
        if nx and key in self.kv:
            return False
        self.kv[key] = str(val)
        return True

    async def eval(self, script: str, _numkeys: int, *args: Any) -> int:
        if self.fail:
            raise ConnectionError("Redis unreachable")
        key = str(args[0])
        if "INCR" in script and "KEYS[1]" in script and "INCRBY" not in script:
            cur = int(self.kv.get(key, "0")) + 1
            self.kv[key] = str(cur)
            return cur
        if "INCRBY" in script:
            baseline, count, quota = int(args[1]), int(args[2]), int(args[3])
            if key not in self.kv:
                self.kv[key] = str(baseline)
            cur = int(self.kv[key])
            if cur + count > quota:
                return -1
            self.kv[key] = str(cur + count)
            return cur + count
        if "KEEPTTL" in script:
            count = int(args[1])
            if key not in self.kv:
                return 0
            new_val = max(0, int(self.kv[key]) - count)
            self.kv[key] = str(new_val)
            return new_val
        if "DEL" in script:
            owner = str(args[1])
            if self.kv.get(key) == owner:
                del self.kv[key]
                return 1
            return 0
        return 0


async def test_redis_lua_rate_limit_quota_and_fail_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = get_settings()
    orig_env = settings.app_env
    orig_fail_open = settings.otlp_rate_limit_fail_open
    fake = _FakeRedis()
    monkeypatch.setattr(limiter_mod, "get_redis_client", lambda: fake)
    lim = DistributedOtlpLimiter()

    try:
        assert await lim.allow_rate("cred:1", 2) is True
        assert await lim.allow_rate("cred:1", 2) is True
        assert await lim.allow_rate("cred:1", 2) is False

        assert await lim.check_and_reserve_quota("org:1", 5, 10, baseline_used=2) is True
        assert await lim.check_and_reserve_quota("org:1", 4, 10, baseline_used=2) is False
        await lim.refund_quota("org:1", 2)
        assert await lim.check_and_reserve_quota("org:1", 4, 10, baseline_used=2) is True

        # Fail-closed in production when Redis goes down
        fake.fail = True
        settings.app_env = "production"
        settings.otlp_rate_limit_fail_open = False
        with pytest.raises(RateLimitBackendUnavailableError):
            await lim.allow_rate("cred:1", 2)
        with pytest.raises(RateLimitBackendUnavailableError):
            await lim.check_and_reserve_quota("org:1", 1, 10)
    finally:
        settings.app_env = orig_env
        settings.otlp_rate_limit_fail_open = orig_fail_open


async def test_distributed_scheduler_lock_ownership_and_outage(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.detection import scheduler as sched_mod

    settings = get_settings()
    orig_env = settings.app_env
    fake = _FakeRedis()
    monkeypatch.setattr(sched_mod, "get_redis_client", lambda: fake)

    called = 0

    async def _fake_cycle(_session: Any, trigger: str = "scheduled") -> None:
        nonlocal called
        called += 1

    monkeypatch.setattr(sched_mod, "run_detection_cycle", _fake_cycle)
    sched = DetectionScheduler()

    try:
        # Acquires lock, runs once, and releases lock cleanly
        assert await sched.run_once_with_lock(lease_seconds=30) is True
        assert called == 1
        assert "tracepilot:detection:cycle_lock" not in fake.kv

        # Another worker holds lock -> skipped
        fake.kv["tracepilot:detection:cycle_lock"] = "other-worker"
        assert await sched.run_once_with_lock(lease_seconds=30) is False
        assert called == 1

        # Redis outage in production -> MUST NOT run duplicate cycles
        fake.fail = True
        settings.app_env = "production"
        assert await sched.run_once_with_lock(lease_seconds=30) is False
        assert called == 1
    finally:
        settings.app_env = orig_env
