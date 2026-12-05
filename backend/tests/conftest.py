"""Test environment defaults.

These values are set before application modules are imported. Integration tests
use a dedicated PostgreSQL database and Redis database number so they do not
share state with the Compose application.
"""

from __future__ import annotations

import os
import tempfile

os.environ["APP_ENV"] = "test"
os.environ["APP_NAME"] = "CareDocs"
os.environ["APP_VERSION"] = "0.1.0"
os.environ["LOG_LEVEL"] = "INFO"
os.environ["POSTGRES_HOST"] = os.environ.get("TEST_POSTGRES_HOST", "127.0.0.1")
os.environ["POSTGRES_PORT"] = os.environ.get("TEST_POSTGRES_PORT", "5432")
os.environ["POSTGRES_USER"] = os.environ.get("TEST_POSTGRES_USER", "caredocs")
os.environ["POSTGRES_PASSWORD"] = os.environ.get("TEST_POSTGRES_PASSWORD", "caredocs")
os.environ["POSTGRES_DB"] = os.environ.get("TEST_POSTGRES_DB", "caredocs_test")
os.environ["REDIS_URL"] = os.environ.get("TEST_REDIS_URL", "redis://127.0.0.1:6379/1")
os.environ["CELERY_BROKER_URL"] = os.environ["REDIS_URL"]
os.environ["STORAGE_ROOT"] = tempfile.mkdtemp(prefix="caredocs-test-storage-")
os.environ["CORS_ORIGINS"] = "http://localhost:5173,http://127.0.0.1:8080"
os.environ["FRONTEND_URL"] = "http://localhost:5173"
