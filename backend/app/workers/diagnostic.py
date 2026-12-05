"""Infrastructure diagnostic tasks.

These tasks confirm that Redis accepted a message, a worker ran it, and
PostgreSQL stored the outcome. They do not read or process documents.
"""

from __future__ import annotations

import logging
import uuid

from celery import Task

from app.db.session import session_scope
from app.domain.lifecycle import JobStatus, ensure_job_transition
from app.models.records import ProcessingAttempt
from app.repositories.jobs import JobRepository
from app.workers.celery_app import celery_app
from app.workers.errors import DiagnosticFailure, RecoverableError
from app.workers.retry import should_retry

logger = logging.getLogger(__name__)


def _record_failure(
    job_id: uuid.UUID, attempt_id: uuid.UUID | None, detail: str, *, requeue: bool
) -> None:
    with session_scope() as session:
        repository = JobRepository(session)
        job = repository.get(job_id)
        if job is None:
            return
        attempt = session.get(ProcessingAttempt, attempt_id) if attempt_id is not None else None
        if JobStatus(job.status) is JobStatus.SUCCEEDED:
            return
        repository.mark_failed(job, attempt, detail)
        if requeue and JobStatus(job.status) is JobStatus.FAILED:
            ensure_job_transition(JobStatus.FAILED, JobStatus.QUEUED)
            job.status = JobStatus.QUEUED.value
            job.finished_at = None
            job.error_detail = None


def _run(task: Task, job_id: str, *, fail: bool) -> str:
    parsed = uuid.UUID(job_id)
    with session_scope() as session:
        repository = JobRepository(session)
        job = repository.get(parsed)
        if job is None:
            raise DiagnosticFailure("Diagnostic job does not exist")
        correlation_id = str(job.correlation_id)
        if JobStatus(job.status) is JobStatus.SUCCEEDED:
            return JobStatus.SUCCEEDED.value
        attempt = repository.begin_attempt(
            job, worker_hostname=getattr(task.request, "hostname", None)
        )
        session.flush()
        attempt_id = attempt.id if attempt is not None else None

    try:
        if fail:
            raise DiagnosticFailure("Intentional infrastructure diagnostic failure")
        with session_scope() as session:
            repository = JobRepository(session)
            job = repository.get(parsed)
            if job is None:
                raise DiagnosticFailure("Diagnostic job does not exist")
            attempt = session.get(ProcessingAttempt, attempt_id) if attempt_id is not None else None
            repository.mark_succeeded(job, attempt)
    except Exception as exc:
        detail = (
            str(exc)
            if isinstance(exc, DiagnosticFailure)
            else f"Diagnostic execution failed ({type(exc).__name__})"
        )
        requeue = should_retry(
            exc,
            retries=int(task.request.retries),
            max_retries=int(task.max_retries),
        )
        _record_failure(parsed, attempt_id, detail, requeue=requeue)
        if requeue and isinstance(exc, RecoverableError):
            raise task.retry(exc=exc) from exc
        raise

    logger.info(
        "diagnostic.completed",
        extra={"job_id": job_id, "correlation_id": correlation_id},
    )
    return JobStatus.SUCCEEDED.value


@celery_app.task(  # type: ignore[untyped-decorator]
    bind=True,
    name="caredocs.diagnostics.ping",
    max_retries=3,
    retry_backoff=True,
    retry_backoff_max=60,
    retry_jitter=True,
    acks_late=True,
    soft_time_limit=20,
    time_limit=30,
)
def diagnostic_ping(self: Task, job_id: str) -> str:
    """Prove the worker can run and record success. This does not process a document."""
    return _run(self, job_id, fail=False)


@celery_app.task(  # type: ignore[untyped-decorator]
    bind=True,
    name="caredocs.diagnostics.fail",
    max_retries=0,
    acks_late=True,
    soft_time_limit=20,
    time_limit=30,
)
def diagnostic_fail(self: Task, job_id: str) -> str:
    """Prove a failed execution is stored. This does not process a document."""
    return _run(self, job_id, fail=True)
