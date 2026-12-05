"""Shared free-tier quota for every worker.

Counters live in Redis. Estimated tokens are reserved before the request and
are not treated as a provider invoice. A local zero-dollar setting does not
prove the provider account is on a free tier.
"""

from __future__ import annotations

from collections.abc import Callable

import redis

from app.core.config import Settings
from app.extraction.exceptions import ProviderFailure


def reserve_quota(settings: Settings, *, estimated_tokens: int) -> None:
    _with_client(
        settings,
        lambda client: _reserve_all(client, settings, estimated_tokens),
    )


def release_quota(settings: Settings, *, estimated_tokens: int) -> None:
    _with_client(
        settings,
        lambda client: _adjust_reservation(client, estimated_tokens, release=True),
    )


def reconcile_quota(settings: Settings, *, estimated_tokens: int, actual_tokens: int) -> None:
    _with_client(
        settings,
        lambda client: _adjust_tokens(client, actual_tokens - estimated_tokens),
    )


def _with_client(settings: Settings, operation: Callable[[redis.Redis], None]) -> None:
    client = redis.Redis.from_url(
        settings.redis_url, socket_timeout=settings.readiness_timeout_seconds
    )
    try:
        operation(client)
    except redis.RedisError as exc:
        raise ProviderFailure("The extraction quota store is unavailable.", retryable=True) from exc
    finally:
        client.close()


def _reserve_all(client: redis.Redis, settings: Settings, estimated_tokens: int) -> None:
    plan = (
        ("caredocs:llm:requests:minute", 60, settings.llm_max_requests_per_minute, 1),
        ("caredocs:llm:requests:day", 86400, settings.llm_max_requests_per_day, 1),
        ("caredocs:llm:tokens:minute", 60, settings.llm_max_tokens_per_minute, estimated_tokens),
        ("caredocs:llm:tokens:day", 86400, settings.llm_max_tokens_per_day, estimated_tokens),
    )
    reserved: list[tuple[str, int]] = []
    try:
        for key, ttl, limit, amount in plan:
            _reserve(client, key, ttl, limit, amount)
            reserved.append((key, amount))
    except ProviderFailure:
        for key, amount in reserved:
            _floor(client, key, -amount)
        raise


def _adjust_reservation(client: redis.Redis, estimated_tokens: int, *, release: bool) -> None:
    delta = -1 if release else 1
    token_delta = -estimated_tokens if release else estimated_tokens
    for key in ("caredocs:llm:requests:minute", "caredocs:llm:requests:day"):
        _floor(client, key, delta)
    _adjust_tokens(client, token_delta)


def _adjust_tokens(client: redis.Redis, delta: int) -> None:
    if delta == 0:
        return
    for key in ("caredocs:llm:tokens:minute", "caredocs:llm:tokens:day"):
        _floor(client, key, delta)


def _floor(client: redis.Redis, key: str, delta: int) -> None:
    value = int(client.incrby(key, delta))
    if value < 0:
        client.delete(key)


def _reserve(client: redis.Redis, key: str, ttl: int, limit: int, amount: int) -> None:
    count = int(client.incrby(key, amount))
    if count == amount:
        client.expire(key, ttl)
    if count > limit:
        client.decrby(key, amount)
        raise ProviderFailure(
            "The configured extraction quota is exhausted. Parsed text is unchanged.",
            retryable=True,
        )
