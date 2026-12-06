"""Fixtures that talk to PostgreSQL and Redis."""

from __future__ import annotations

import os
import re
import signal
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import quote_plus, urlparse

import pytest
import redis
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_session_factory, reset_engine

BACKEND_ROOT = Path(__file__).resolve().parents[2]
_DATABASE_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _admin_engine() -> Engine:
    settings = get_settings()
    user = quote_plus(settings.postgres_user)
    password = quote_plus(settings.postgres_password.get_secret_value())
    last_error: Exception | None = None
    for database in ("postgres", "template1"):
        url = (
            f"postgresql+psycopg://{user}:{password}"
            f"@{settings.postgres_host}:{settings.postgres_port}/{database}"
        )
        engine = create_engine(
            url,
            isolation_level="AUTOCOMMIT",
            connect_args={"connect_timeout": 3},
        )
        try:
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
            return engine
        except Exception as exc:
            last_error = exc
            engine.dispose()
    assert last_error is not None
    raise last_error


@pytest.fixture(scope="session")
def migrated_database() -> Iterator[None]:
    try:
        admin = _admin_engine()
    except Exception as exc:
        pytest.skip(f"PostgreSQL is not available ({type(exc).__name__})")

    settings = get_settings()
    database = settings.postgres_db
    _refuse_live_targets(settings)
    if _DATABASE_NAME.fullmatch(database) is None:
        raise RuntimeError("Refusing to create a database with an unexpected name")
    with admin.connect() as connection:
        exists = connection.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :name"),
            {"name": database},
        ).scalar()
        if exists is None:
            connection.execute(text(f'CREATE DATABASE "{database}"'))
    admin.dispose()

    get_settings.cache_clear()
    reset_engine()
    config = Config(str(BACKEND_ROOT / "alembic.ini"))
    _assert_connected_database(get_settings().postgres_db)
    command.upgrade(config, "head")
    _assert_connected_database(get_settings().postgres_db)
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    yield
    reset_engine()


def _refuse_live_targets(settings: Settings) -> None:
    database = settings.postgres_db
    if database == "caredocs" or not database.endswith("_test"):
        raise RuntimeError(
            "Refusing to migrate a database whose name is not a dedicated test database."
        )
    redis_url = urlparse(settings.redis_url)
    redis_db = (redis_url.path or "/0").removeprefix("/") or "0"
    if redis_db == "0":
        raise RuntimeError("Refusing to flush Redis database 0, which is the application cache.")


def _assert_connected_database(expected: str) -> None:
    from app.db.session import get_engine

    engine = get_engine()
    with engine.connect() as connection:
        current = connection.execute(text("SELECT current_database()")).scalar()
    if current != expected or not str(current).endswith("_test"):
        raise RuntimeError("The connected database is not the isolated test database.")


@pytest.fixture
def db_session(migrated_database: None) -> Iterator[Session]:
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture(scope="session")
def redis_client(migrated_database: None) -> Iterator[redis.Redis]:
    client = redis.Redis.from_url(
        os.environ["REDIS_URL"], socket_connect_timeout=2, socket_timeout=2
    )
    try:
        client.ping()
    except Exception as exc:
        pytest.skip(f"Redis is not available ({type(exc).__name__})")
    client.flushdb()
    yield client
    client.close()


@pytest.fixture(scope="session")
def celery_worker(redis_client: redis.Redis) -> Iterator[subprocess.Popen[str]]:
    log_dir = Path(tempfile.mkdtemp(prefix="caredocs-worker-"))
    log_path = log_dir / "worker.log"
    log_file = log_path.open("w", encoding="utf-8")
    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "celery",
            "-A",
            "app.workers.celery_app:celery_app",
            "worker",
            "--pool",
            "solo",
            "--concurrency",
            "1",
            "--loglevel",
            "INFO",
            "-Q",
            "diagnostics,documents",
        ],
        cwd=BACKEND_ROOT,
        env=env,
        stdout=log_file,
        stderr=subprocess.STDOUT,
        text=True,
        start_new_session=True,
    )
    ready = False
    deadline = time.monotonic() + 45
    try:
        while time.monotonic() < deadline:
            if process.poll() is not None:
                break
            contents = log_path.read_text(encoding="utf-8", errors="replace")
            if " ready." in contents or "ready." in contents.lower():
                ready = True
                break
            time.sleep(0.3)
        if not ready:
            excerpt = log_path.read_text(encoding="utf-8", errors="replace")[-4000:]
            pytest.fail(f"Celery worker did not become ready.\n{excerpt}")
        yield process
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGTERM)
            try:
                process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait(timeout=5)
        log_file.close()
