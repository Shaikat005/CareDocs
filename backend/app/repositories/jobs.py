"""Persistence helpers for processing jobs and attempts."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.lifecycle import JobStatus, ensure_job_transition
from app.models.records import ProcessingAttempt, ProcessingJob


class JobRepository:
    """Read and update job rows. Callers own the transaction."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, job_id: uuid.UUID) -> ProcessingJob | None:
        return self._session.get(ProcessingJob, job_id)

    def get_by_idempotency_key(self, idempotency_key: str) -> ProcessingJob | None:
        statement = select(ProcessingJob).where(ProcessingJob.idempotency_key == idempotency_key)
        return self._session.scalars(statement).one_or_none()

    def create_diagnostic(self, *, correlation_id: uuid.UUID) -> ProcessingJob:
        job_id = uuid.uuid4()
        job = ProcessingJob(
            id=job_id,
            document_id=None,
            job_type="diagnostic",
            status=JobStatus.QUEUED.value,
            idempotency_key=f"diagnostic:{job_id}",
            correlation_id=correlation_id,
            progress=0,
            attempt_count=0,
        )
        self._session.add(job)
        return job

    def lock(self, job_id: uuid.UUID) -> ProcessingJob | None:
        statement = select(ProcessingJob).where(ProcessingJob.id == job_id).with_for_update()
        return self._session.scalars(statement).one_or_none()

    def create_document_job(
        self,
        *,
        document_id: uuid.UUID,
        correlation_id: uuid.UUID,
        job_type: str = "document_processing",
    ) -> ProcessingJob:
        job_id = uuid.uuid4()
        job = ProcessingJob(
            id=job_id,
            document_id=document_id,
            job_type=job_type,
            status=JobStatus.QUEUED.value,
            idempotency_key=f"document:{document_id}:{job_id}",
            correlation_id=correlation_id,
            progress=0,
            attempt_count=0,
        )
        self._session.add(job)
        return job

    def set_progress(self, job: ProcessingJob, progress: int) -> None:
        job.progress = max(0, min(progress, 100))

    def requeue(self, job: ProcessingJob) -> None:
        ensure_job_transition(JobStatus(job.status), JobStatus.QUEUED)
        job.status = JobStatus.QUEUED.value
        job.error_code = None
        job.error_detail = None
        job.finished_at = None

    def mark_publish_failed(self, job: ProcessingJob) -> None:
        ensure_job_transition(JobStatus(job.status), JobStatus.FAILED)
        job.status = JobStatus.FAILED.value
        job.error_detail = "The task could not be published to the broker."
        job.finished_at = datetime.now(UTC)

    def begin_attempt(
        self, job: ProcessingJob, *, worker_hostname: str | None
    ) -> ProcessingAttempt | None:
        """Move a queued job to running, or return None when the job already succeeded.

        A redelivered message for a job that is already running reuses the open
        attempt instead of appending a duplicate. This is at-least-once handling,
        not exactly-once execution.
        """
        status = JobStatus(job.status)
        if status is JobStatus.SUCCEEDED:
            return None
        if status is JobStatus.RUNNING:
            statement = (
                select(ProcessingAttempt)
                .where(ProcessingAttempt.job_id == job.id)
                .order_by(ProcessingAttempt.attempt_number.desc())
            )
            return self._session.scalars(statement).first()

        ensure_job_transition(status, JobStatus.RUNNING)
        now = datetime.now(UTC)
        job.status = JobStatus.RUNNING.value
        job.started_at = job.started_at or now
        job.progress = 10
        job.attempt_count += 1
        job.error_detail = None
        attempt = ProcessingAttempt(
            job_id=job.id,
            attempt_number=job.attempt_count,
            status=JobStatus.RUNNING.value,
            worker_hostname=worker_hostname,
            started_at=now,
        )
        self._session.add(attempt)
        return attempt

    def mark_succeeded(self, job: ProcessingJob, attempt: ProcessingAttempt | None) -> None:
        if JobStatus(job.status) is JobStatus.SUCCEEDED:
            return
        ensure_job_transition(JobStatus(job.status), JobStatus.SUCCEEDED)
        now = datetime.now(UTC)
        job.status = JobStatus.SUCCEEDED.value
        job.progress = 100
        job.finished_at = now
        job.error_detail = None
        if attempt is not None:
            attempt.status = JobStatus.SUCCEEDED.value
            attempt.finished_at = now
            attempt.error_detail = None

    def mark_failed(
        self,
        job: ProcessingJob,
        attempt: ProcessingAttempt | None,
        error_detail: str,
        *,
        error_code: str | None = None,
    ) -> None:
        if JobStatus(job.status) is JobStatus.FAILED:
            job.error_detail = error_detail
            job.error_code = error_code or job.error_code
            return
        ensure_job_transition(JobStatus(job.status), JobStatus.FAILED)
        now = datetime.now(UTC)
        job.status = JobStatus.FAILED.value
        job.error_code = error_code
        job.error_detail = error_detail
        job.finished_at = now
        if attempt is not None:
            attempt.status = JobStatus.FAILED.value
            attempt.error_detail = error_detail
            attempt.finished_at = now
