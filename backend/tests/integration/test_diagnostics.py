"""Broker, worker, and job-status checks. These do not process documents."""

from __future__ import annotations

import uuid

import pytest

from app.core.exceptions import TaskPublishError
from app.db.session import session_scope
from app.domain.lifecycle import JobStatus
from app.repositories.jobs import JobRepository
from app.services.diagnostics import submit_diagnostic, wait_for_job
from app.workers.diagnostic import diagnostic_ping


@pytest.mark.integration
def test_publish_failure_is_stored_without_the_broker_exception(
    migrated_database: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def explode(*_args: object, **_kwargs: object) -> None:
        raise ConnectionError("redis://:supersecret@broker:6379/0 is down")

    monkeypatch.setattr("app.services.diagnostics.diagnostic_ping.apply_async", explode)
    with pytest.raises(TaskPublishError) as caught:
        submit_diagnostic(should_fail=False)

    with session_scope() as session:
        job = JobRepository(session).get(uuid.UUID(caught.value.job_id))
        assert job is not None
        assert job.status == JobStatus.FAILED.value
        assert job.error_detail == "The task could not be published to the broker."
        assert "supersecret" not in (job.error_detail or "")


@pytest.mark.integration
def test_diagnostic_success_is_persisted(celery_worker: object) -> None:
    job_id = submit_diagnostic(should_fail=False)
    job = wait_for_job(job_id, timeout_seconds=30)
    assert job.status == JobStatus.SUCCEEDED.value
    assert job.attempt_count == 1
    assert job.error_detail is None

    diagnostic_ping.apply(args=[str(job_id)])
    repeated = wait_for_job(job_id, timeout_seconds=5)
    assert repeated.status == JobStatus.SUCCEEDED.value
    assert repeated.attempt_count == 1


@pytest.mark.integration
def test_diagnostic_failure_is_persisted(celery_worker: object) -> None:
    job_id = submit_diagnostic(should_fail=True)
    job = wait_for_job(job_id, timeout_seconds=30)
    assert job.status == JobStatus.FAILED.value
    assert job.error_detail == "Intentional infrastructure diagnostic failure"
    with session_scope() as session:
        attempts = JobRepository(session).get(job_id)
        assert attempts is not None
        assert len(attempts.attempts) == 1
        assert attempts.attempts[0].status == JobStatus.FAILED.value
        assert attempts.attempts[0].error_detail == job.error_detail
