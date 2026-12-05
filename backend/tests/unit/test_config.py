"""Settings validation."""

from urllib.parse import quote_plus

import pytest
from pydantic import SecretStr, ValidationError

from app.core.config import Settings


def test_database_url_encodes_the_password() -> None:
    settings = Settings(
        _env_file=None,
        postgres_user="caredocs",
        postgres_password=SecretStr("p@ss word"),
        postgres_host="db.internal",
        postgres_port=5432,
        postgres_db="caredocs",
        database_url=None,
    )
    password = quote_plus("p@ss word")
    assert (
        settings.sqlalchemy_url()
        == f"postgresql+psycopg://caredocs:{password}@db.internal:5432/caredocs"
    )


def test_explicit_database_url_is_used() -> None:
    settings = Settings(
        _env_file=None,
        database_url="postgresql+psycopg://caredocs:caredocs@db:5432/caredocs",
    )
    assert settings.sqlalchemy_url().endswith("@db:5432/caredocs")


def test_broker_url_defaults_to_redis() -> None:
    settings = Settings(_env_file=None, redis_url="redis://cache:6379/0", celery_broker_url=None)
    assert settings.broker_url() == "redis://cache:6379/0"


@pytest.mark.parametrize(
    "kwargs",
    [
        {"log_level": "VERBOSE"},
        {"cors_origins": "*"},
        {"frontend_url": "ftp://files.example"},
        {"app_name": ""},
        {"redis_url": "http://localhost:6379"},
        {"database_url": "mysql://localhost/caredocs"},
        {"ocr_language": "english"},
        {
            "processing_task_soft_time_limit_seconds": 30,
            "processing_task_time_limit_seconds": 30,
        },
    ],
)
def test_invalid_settings_are_rejected(kwargs: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **kwargs)  # type: ignore[arg-type]


def test_secret_password_is_not_shown_in_repr() -> None:
    settings = Settings(_env_file=None, postgres_password=SecretStr("supersecret"))
    assert "supersecret" not in repr(settings)
