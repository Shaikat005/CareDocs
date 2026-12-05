"""Readiness checks must not return connection details."""

import pytest

from app.core.config import get_settings
from app.services.health import check_postgres, check_redis


def test_postgres_failure_is_generic(monkeypatch: pytest.MonkeyPatch) -> None:
    def explode(_settings: object) -> object:
        raise RuntimeError("postgresql://caredocs:supersecret@db/caredocs")

    monkeypatch.setattr("app.services.health.get_engine", explode)
    result = check_postgres(get_settings())
    assert result.status == "down"
    assert result.detail == "PostgreSQL is unavailable"
    assert "supersecret" not in (result.detail or "")


def test_redis_failure_is_generic(monkeypatch: pytest.MonkeyPatch) -> None:
    class BrokenRedis:
        @staticmethod
        def from_url(*_args: object, **_kwargs: object) -> object:
            raise RuntimeError("redis://:supersecret@cache:6379/0")

    monkeypatch.setattr("app.services.health.redis", BrokenRedis)
    result = check_redis(get_settings())
    assert result.status == "down"
    assert result.detail == "Redis is unavailable"
    assert "supersecret" not in (result.detail or "")
