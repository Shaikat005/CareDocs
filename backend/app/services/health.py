"""Liveness and readiness checks.

Readiness talks to PostgreSQL and Redis. Failure details returned to callers
are generic so connection strings and passwords never leave the process.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from typing import Literal

import redis
from pydantic import BaseModel, Field
from sqlalchemy import text

from app.core.config import Settings
from app.db.session import get_engine

logger = logging.getLogger(__name__)

CheckStatus = Literal["up", "down"]


class DependencyCheck(BaseModel):
    status: CheckStatus
    latency_ms: float = Field(ge=0)
    detail: str | None = None


class ReadinessReport(BaseModel):
    status: Literal["ready", "not_ready"]
    checks: dict[str, DependencyCheck]


def check_postgres(settings: Settings) -> DependencyCheck:
    started = time.perf_counter()
    try:
        engine = get_engine(settings)
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception as exc:
        logger.warning("postgres readiness check failed", extra={"error_type": type(exc).__name__})
        return DependencyCheck(
            status="down",
            latency_ms=_elapsed_ms(started),
            detail="PostgreSQL is unavailable",
        )
    return DependencyCheck(status="up", latency_ms=_elapsed_ms(started))


def check_redis(settings: Settings) -> DependencyCheck:
    started = time.perf_counter()
    try:
        client = redis.Redis.from_url(
            settings.redis_url,
            socket_connect_timeout=settings.readiness_timeout_seconds,
            socket_timeout=settings.readiness_timeout_seconds,
        )
        try:
            client.ping()
        finally:
            client.close()
    except Exception as exc:
        logger.warning("redis readiness check failed", extra={"error_type": type(exc).__name__})
        return DependencyCheck(
            status="down",
            latency_ms=_elapsed_ms(started),
            detail="Redis is unavailable",
        )
    return DependencyCheck(status="up", latency_ms=_elapsed_ms(started))


Checker = Callable[[Settings], DependencyCheck]


class HealthService:
    """Compose dependency checks into a readiness report."""

    def __init__(
        self,
        settings: Settings,
        *,
        postgres_checker: Checker | None = None,
        redis_checker: Checker | None = None,
    ) -> None:
        self._settings = settings
        self._postgres_checker = postgres_checker or check_postgres
        self._redis_checker = redis_checker or check_redis

    def readiness(self) -> ReadinessReport:
        checks = {
            "postgresql": self._postgres_checker(self._settings),
            "redis": self._redis_checker(self._settings),
        }
        ready = all(check.status == "up" for check in checks.values())
        return ReadinessReport(status="ready" if ready else "not_ready", checks=checks)


def _elapsed_ms(started: float) -> float:
    return round((time.perf_counter() - started) * 1000, 2)
