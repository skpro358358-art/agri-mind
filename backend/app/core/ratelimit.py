"""Sliding-window rate limiter. In-memory by default (one API process); Redis when REDIS_URL works.
For several API workers in prod, use the Redis backend so limits are shared."""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque


class MemoryLimiter:
    def __init__(self):
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str, limit: int, window_s: int) -> bool:
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and q[0] <= now - window_s:
                q.popleft()
            if len(q) >= limit:
                return False
            q.append(now)
            return True

    def reset(self):
        with self._lock:
            self._hits.clear()


class RedisLimiter:
    def __init__(self, url: str):
        import redis  # optional dependency
        self.r = redis.Redis.from_url(url)

    def allow(self, key: str, limit: int, window_s: int) -> bool:
        now = time.time()
        k = f"rl:{key}"
        p = self.r.pipeline()
        p.zremrangebyscore(k, 0, now - window_s)
        p.zcard(k)
        p.zadd(k, {str(now): now})
        p.expire(k, window_s)
        _, count, *_ = p.execute()
        return count < limit


limiter = MemoryLimiter()
