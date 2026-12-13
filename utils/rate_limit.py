"""Thread-safe sliding-window rate limiter with optional Redis shared backend."""

import logging
import threading
import time
from collections import defaultdict, deque
from typing import Deque, Dict, Optional

from fastapi import HTTPException, Request, status

logger = logging.getLogger("snack_city.rate_limit")
_REDIS_RETRY_SECONDS = 30


class SlidingWindowRateLimiter:
    """Rate limiter supporting shared Redis in multi-worker production and in-memory fallback."""

    def __init__(self, redis_client=None) -> None:
        self._lock = threading.Lock()
        self._buckets: Dict[str, Deque[float]] = defaultdict(deque)
        self._redis = redis_client
        self._redis_checked = redis_client is not None
        self._redis_retry_after = 0.0

    def _get_redis(self):
        if self._redis is not None:
            return self._redis
        now = time.monotonic()
        if self._redis_checked and now < self._redis_retry_after:
            return None
        self._redis_checked = True
        try:
            from config.settings import settings

            redis_url = (getattr(settings, "REDIS_URL", "") or "").strip()
            if not redis_url:
                self._redis_retry_after = now + _REDIS_RETRY_SECONDS
                return None
            import redis  # type: ignore

            client = redis.Redis.from_url(redis_url, decode_responses=True, socket_connect_timeout=1.5)
            client.ping()
            self._redis = client
            self._redis_retry_after = 0.0
            logger.info("Connected Redis shared rate limiter.")
            return self._redis
        except Exception as exc:
            self._redis_retry_after = time.monotonic() + _REDIS_RETRY_SECONDS
            logger.warning("Redis unavailable (%s); falling back to in-memory rate limiter.", exc)
            return None

    @property
    def backend_name(self) -> str:
        return "redis" if self._get_redis() is not None else "memory"

    def set_redis_client(self, client: Optional[object]) -> None:
        self._redis = client
        self._redis_checked = True
        self._redis_retry_after = 0.0

    def check(self, key: str, max_requests: int, window_seconds: int) -> None:
        r_client = self._get_redis()
        if r_client is not None:
            try:
                redis_key = f"uh_pos:rl:{key}"
                pipe = r_client.pipeline()
                pipe.incr(redis_key, 1)
                pipe.ttl(redis_key)
                count, ttl = pipe.execute()
                if ttl is None or int(ttl) < 0:
                    r_client.expire(redis_key, window_seconds)
                if int(count) > max_requests:
                    raise HTTPException(
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                        detail="Too many requests. Please wait a moment and try again.",
                    )
                return
            except HTTPException:
                raise
            except Exception as exc:
                logger.warning("Redis rate-limit check failed (%s); falling back to memory.", exc)

        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            q = self._buckets[key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= max_requests:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many requests. Please wait a moment and try again.",
                )
            q.append(now)

    def clear(self) -> None:
        with self._lock:
            self._buckets.clear()
        if self._redis is not None:
            try:
                for k in self._redis.scan_iter("uh_pos:rl:*"):
                    self._redis.delete(k)
            except Exception:
                pass


rate_limiter = SlidingWindowRateLimiter()


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"
