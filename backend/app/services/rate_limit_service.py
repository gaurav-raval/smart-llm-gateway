"""Redis-backed sliding-window requests-per-minute (RPM) rate limiter.

Uses a short Lua script so check-and-increment runs atomically inside Redis
with a single network round-trip. When Redis is unavailable in local dev or
unit tests, falls back cleanly to a simple in-memory sliding window and logs
a warning.
"""

from __future__ import annotations

import logging
import time
import uuid
from collections import deque
from dataclasses import dataclass
from typing import Any, Deque, Dict

logger = logging.getLogger(__name__)

# Atomic sliding-window RPM script using a Redis Sorted Set (ZSET).
_RPM_SLIDING_WINDOW_LUA = """
local key = KEYS[1]
local limit = tonumber(ARGV[1])
local window_seconds = tonumber(ARGV[2])
local now = tonumber(ARGV[3])
local member = ARGV[4]

local cutoff = now - window_seconds
redis.call('ZREMRANGEBYSCORE', key, '-inf', cutoff)

local current = redis.call('ZCARD', key)
if current < limit then
    redis.call('ZADD', key, now, member)
    redis.call('EXPIRE', key, window_seconds * 2)
    return {1, limit - current - 1, 0}
else
    local oldest = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
    local retry_after = window_seconds
    if #oldest >= 2 then
        retry_after = math.max(1, math.ceil((tonumber(oldest[2]) + window_seconds) - now))
    end
    return {0, 0, retry_after}
end
"""


@dataclass(frozen=True)
class RateLimitDecision:
    """Result of checking a client's RPM rate limit."""

    allowed: bool
    limit: int
    remaining: int
    retry_after_seconds: int
    backend: str  # "redis" or "memory-fallback"


class RateLimitService:
    """Enforces requests-per-minute limits per API-key scope."""

    def __init__(
        self,
        requests_per_minute: int = 30,
        window_seconds: int = 60,
        redis_client: Any = None,
    ) -> None:
        self.requests_per_minute = requests_per_minute
        self.window_seconds = window_seconds
        self.redis_client = redis_client
        self._memory_windows: Dict[str, Deque[float]] = {}

    def _check_memory(self, scope_id: str, now: float) -> RateLimitDecision:
        window = self._memory_windows.setdefault(scope_id, deque())
        cutoff = now - self.window_seconds
        while window and window[0] <= cutoff:
            window.popleft()

        if len(window) < self.requests_per_minute:
            window.append(now)
            remaining = self.requests_per_minute - len(window)
            return RateLimitDecision(
                allowed=True,
                limit=self.requests_per_minute,
                remaining=remaining,
                retry_after_seconds=0,
                backend="memory-fallback",
            )

        retry_after = max(1, int(round((window[0] + self.window_seconds) - now)))
        return RateLimitDecision(
            allowed=False,
            limit=self.requests_per_minute,
            remaining=0,
            retry_after_seconds=retry_after,
            backend="memory-fallback",
        )

    async def check(self, scope_id: str) -> RateLimitDecision:
        """Check and consume one request slot for `scope_id`."""
        now = time.time()
        redis_key = f"smartgw:rl:rpm:{scope_id}"

        if self.redis_client is not None:
            try:
                member = f"{now:.6f}:{uuid.uuid4().hex[:8]}"
                result = await self.redis_client.eval(
                    _RPM_SLIDING_WINDOW_LUA,
                    1,
                    redis_key,
                    str(self.requests_per_minute),
                    str(self.window_seconds),
                    f"{now:.6f}",
                    member,
                )
                allowed = int(result[0]) == 1
                remaining = int(result[1])
                retry_after = int(result[2])
                return RateLimitDecision(
                    allowed=allowed,
                    limit=self.requests_per_minute,
                    remaining=remaining,
                    retry_after_seconds=retry_after,
                    backend="redis",
                )
            except Exception as exc:
                logger.warning(
                    "Redis rate limiter unavailable (%s); falling back to in-memory window.",
                    exc.__class__.__name__,
                )

        return self._check_memory(scope_id, now)
