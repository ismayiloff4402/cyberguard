"""Fixed-window rate limiter backed by Redis, with an in-process fallback for development."""
from __future__ import annotations

import logging
import threading
import time

import redis

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class RateLimitExceeded(Exception):
    def __init__(self, retry_after: int):
        super().__init__("Rate limit exceeded")
        self.retry_after = retry_after


class RateLimiter:
    def __init__(self, redis_url: str | None):
        self._redis = None
        self._memory: dict[str, tuple[int, float]] = {}
        self._lock = threading.Lock()
        if redis_url:
            try:
                client = redis.Redis.from_url(redis_url, socket_timeout=1, socket_connect_timeout=1)
                client.ping()
                self._redis = client
            except Exception:  # noqa: BLE001
                logger.warning("Redis unavailable; using in-memory rate limiting")

    def hit(self, key: str, limit: int, window_seconds: int) -> None:
        if limit <= 0:
            return
        bucket = int(time.time() // window_seconds)
        full_key = f"rl:{key}:{bucket}"
        retry_after = window_seconds - int(time.time() % window_seconds)
        if self._redis is not None:
            try:
                pipe = self._redis.pipeline()
                pipe.incr(full_key)
                pipe.expire(full_key, window_seconds + 5)
                count = pipe.execute()[0]
                if count > limit:
                    raise RateLimitExceeded(retry_after)
                return
            except RateLimitExceeded:
                raise
            except Exception:  # noqa: BLE001 - fall back if Redis hiccups
                pass
        with self._lock:
            now = time.time()
            for k in [k for k, (_, exp) in self._memory.items() if exp < now]:
                self._memory.pop(k, None)
            count, exp = self._memory.get(full_key, (0, now + window_seconds))
            count += 1
            self._memory[full_key] = (count, exp)
            if count > limit:
                raise RateLimitExceeded(retry_after)

    def acquire_lock(self, key: str, ttl_seconds: int) -> bool:
        """Set-if-absent lock (used for per-target scan cooldown across all tenants)."""
        if self._redis is not None:
            try:
                return bool(self._redis.set(f"lock:{key}", "1", nx=True, ex=ttl_seconds))
            except Exception:  # noqa: BLE001
                pass
        with self._lock:
            now = time.time()
            exp = self._memory.get(f"lock:{key}", (0, 0))[1]
            if exp > now:
                return False
            self._memory[f"lock:{key}"] = (1, now + ttl_seconds)
            return True

    def reset(self) -> None:
        with self._lock:
            self._memory.clear()


_limiter: RateLimiter | None = None


def get_limiter() -> RateLimiter:
    global _limiter
    if _limiter is None:
        settings = get_settings()
        _limiter = RateLimiter(None if settings.environment == "test" else settings.redis_url)
    return _limiter
