"""Submit the infrastructure diagnostic and wait for its persisted outcome.

The job row is committed before the Redis message is published. If publishing
fails, the row is marked failed and the exception is raised. A future outbox
publisher can retry rows that remain QUEUED without a broker acknowledgement.
This path is at-least-once. It is not exactly-once.
"""

from __future__ import annotations

import logging
import time
import uuid

from app.core.exceptions import TaskPublishError
from app.db.session import session_scope
from app.domain.lifecycle import JobStatus
from app.models.records import ProcessingJob
from app.repositories.jobs import JobRepository
from app.workers.diagnostic import diagnostic_fail, diagnostic_ping

logger = logging.getLogger(__name__)

_TERMINAL = {JobStatus.SUCCEEDED.value, JobStatus.FAILED.value}


def submit_diagnostic(*, should_fail: bool) -> uuid.UUID:
    correlation_id = uuid.uuid4()
    with session_scope() as session:
        job = JobRepository(session).create_diagnostic(correlation_id=correlation_id)
        session.flush()
        job_id = job.id

    task = diagnostic_fail if should_fail else diagnostic_ping
    try:
        result = task.apply_async(
            args=[str(job_id)],
            task_id=str(job_id),
            queue="diagnostics",
            headers={"correlation_id": str(correlation_id)},
        )
    except Exception as exc:
        logger.warning(
            "diagnostic publish failed",
            extra={"job_id": str(job_id), "error_type": type(exc).__name__},
        )
        with session_scope() as session:
            stored = JobRepository(session).get(job_id)
            if stored is not None and stored.status == JobStatus.QUEUED.value:
                JobRepository(session).mark_publish_failed(stored)
        raise TaskPublishError(str(job_id)) from exc

    with session_scope() as session:
        stored = JobRepository(session).get(job_id)
        if stored is not None and stored.celery_task_id is None:
            stored.celery_task_id = result.id
    return job_id


def wait_for_job(job_id: uuid.UUID, *, timeout_seconds: float) -> ProcessingJob:
    """Poll PostgreSQL until the job is terminal or the timeout elapses."""
    deadline = time.monotonic() + timeout_seconds
    latest: ProcessingJob | None = None
    while True:
        with session_scope() as session:
            job = JobRepository(session).get(job_id)
            if job is None:
                raise LookupError(f"Diagnostic job {job_id} does not exist")
            session.expunge(job)
            latest = job
        if latest.status in _TERMINAL or time.monotonic() >= deadline:
            return latest
        time.sleep(0.25)
