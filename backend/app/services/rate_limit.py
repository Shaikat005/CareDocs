"""Fixed-window rate limits stored in Redis.

Authentication and upload are limited per client address or user. A Redis
failure rejects the request instead of disabling the limit.
"""

from __future__ import annotations

import redis

from app.core.config import Settings
from app.core.exceptions import AppError


def enforce_rate_limit(settings: Settings, key: str, *, limit: int, window_seconds: int) -> None:
    client = redis.Redis.from_url(
        settings.redis_url, socket_timeout=settings.readiness_timeout_seconds
    )
    try:
        count = int(client.incr(key))
        if count == 1:
            client.expire(key, window_seconds)
    except redis.RedisError as exc:
        raise AppError(
            "The request could not be checked.",
            code="rate_limit_unavailable",
            status_code=503,
        ) from exc
    finally:
        client.close()
    if count > limit:
        raise AppError(
            "Too many requests. Wait a moment and try again.",
            code="rate_limited",
            status_code=429,
        )
