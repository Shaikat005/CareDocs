"""HTTP contract for the foundation API."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.api.v1.health import get_health_service
from app.core.config import get_settings
from app.main import create_app
from app.services.health import DependencyCheck, HealthService
from app.workers.diagnostic import diagnostic_fail, diagnostic_ping


@pytest.fixture
def client() -> Iterator[TestClient]:
    application = create_app()
    with TestClient(application) as test_client:
        yield test_client
    application.dependency_overrides.clear()


def test_application_exposes_the_foundation_routes(client: TestClient) -> None:
    schema = client.get("/openapi.json")
    assert schema.status_code == 200
    paths = schema.json()["paths"]
    assert "/" in paths
    assert "/api/v1/health/live" in paths
    assert "/api/v1/health/ready" in paths
    assert "/api/v1/system/info" in paths
    assert schema.json()["info"]["title"] == "CareDocs"


def test_root_and_liveness(client: TestClient) -> None:
    root = client.get("/")
    assert root.status_code == 200
    assert root.json()["name"] == "CareDocs"
    assert root.json()["tagline"] == "Extract. Validate. Reconcile."
    assert root.headers["X-Request-ID"]

    live = client.get("/api/v1/health/live", headers={"X-Request-ID": "request-123"})
    assert live.status_code == 200
    assert live.json() == {"status": "live", "service": "CareDocs"}
    assert live.headers["X-Request-ID"] == "request-123"


def test_system_info_exposes_only_safe_metadata(client: TestClient) -> None:
    response = client.get("/api/v1/system/info")
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"name", "version", "environment", "title", "tagline"}
    assert body["name"] == "CareDocs"
    assert body["environment"] == "test"
    serialized = response.text.lower()
    assert "postgresql://" not in serialized
    assert "redis://" not in serialized
    assert "secret" not in serialized


def test_unknown_route_uses_the_error_shape(client: TestClient) -> None:
    response = client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == "not_found"
    assert body["error"]["request_id"] == response.headers["X-Request-ID"]


def test_validation_error_does_not_echo_the_raw_input() -> None:
    application = create_app()

    @application.get("/api/v1/search-probe")
    def search_probe(limit: int) -> dict[str, int]:
        return {"limit": limit}

    with TestClient(application) as test_client:
        response = test_client.get("/api/v1/search-probe", params={"limit": "not-a-number"})
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert "input" not in error
    assert "not-a-number" not in response.text


def test_unexpected_errors_hide_exception_text() -> None:
    application = create_app()

    @application.get("/api/v1/boom")
    def boom() -> dict[str, str]:
        raise RuntimeError("password=supersecret")

    with TestClient(application, raise_server_exceptions=False) as test_client:
        response = test_client.get("/api/v1/boom")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert "supersecret" not in response.text
    assert "RuntimeError" not in response.text


def test_readiness_reports_unavailable_when_a_dependency_is_down() -> None:
    application = create_app()

    def down(_settings: object) -> DependencyCheck:
        return DependencyCheck(status="down", latency_ms=1.5, detail="PostgreSQL is unavailable")

    def up(_settings: object) -> DependencyCheck:
        return DependencyCheck(status="up", latency_ms=0.4)

    def service() -> HealthService:
        return HealthService(get_settings(), postgres_checker=down, redis_checker=up)

    application.dependency_overrides[get_health_service] = service
    with TestClient(application) as test_client:
        response = test_client.get("/api/v1/health/ready")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "not_ready"
    assert body["checks"]["postgresql"]["status"] == "down"
    assert body["checks"]["redis"]["status"] == "up"


def test_diagnostic_tasks_are_not_http_routes(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    assert all("diagnostic" not in path for path in paths)
    assert diagnostic_ping.max_retries == 3
    assert diagnostic_ping.retry_backoff is True
    assert diagnostic_ping.retry_backoff_max == 60
    assert diagnostic_ping.retry_jitter is True
    assert diagnostic_fail.max_retries == 0
    assert diagnostic_ping.name == "caredocs.diagnostics.ping"
    assert diagnostic_fail.name == "caredocs.diagnostics.fail"
