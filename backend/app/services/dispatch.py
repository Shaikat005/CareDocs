"""Publish committed jobs to Redis.

The outbox row is stored in the same transaction as the job. Publishing happens
after that commit. If Redis rejects the message, the row stays pending and the
worker sweep tries again. A published message can still be delivered more than
once. Job status in PostgreSQL decides whether that second run does any work.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import session_scope
from app.domain.lifecycle import DocumentStatus, JobStatus, ensure_document_transition
from app.models.records import DispatchOutbox, Document, ProcessingJob
from app.repositories.jobs import JobRepository

logger = logging.getLogger(__name__)
PARSE_TASK = "caredocs.documents.parse"
EXTRACT_TASK = "caredocs.documents.extract"


def add_outbox(
    session: Session, job: ProcessingJob, *, task_name: str = PARSE_TASK
) -> DispatchOutbox:
    row = DispatchOutbox(
        job_id=job.id,
        task_name=task_name,
        queue_name="documents",
        state="PENDING",
    )
    session.add(row)
    session.flush()
    return row


def publish_pending(limit: int = 50) -> int:
    from app.workers.celery_app import celery_app

    published = 0
    with session_scope() as session:
        statement = (
            select(DispatchOutbox)
            .where(DispatchOutbox.state == "PENDING")
            .order_by(DispatchOutbox.created_at)
            .limit(limit)
        )
        rows = list(session.scalars(statement))
        for row in rows:
            try:
                celery_app.send_task(
                    row.task_name,
                    args=[str(row.job_id)],
                    task_id=str(row.job_id),
                    queue=row.queue_name,
                )
            except Exception as exc:
                row.attempt_count += 1
                row.last_error = "The task could not be published to the broker."
                logger.warning(
                    "dispatch publish failed",
                    extra={"job_id": str(row.job_id), "error_type": type(exc).__name__},
                )
                continue
            row.state = "PUBLISHED"
            row.published_at = datetime.now(UTC)
            row.last_error = None
            job = session.get(ProcessingJob, row.job_id)
            if job is not None:
                job.celery_task_id = str(job.id)
            published += 1
    return published


def recover_stale_jobs() -> int:
    settings = get_settings()
    cutoff = datetime.now(UTC) - timedelta(seconds=settings.processing_stale_after_seconds)
    recovered = 0
    with session_scope() as session:
        statement = select(ProcessingJob).where(
            ProcessingJob.job_type.in_(("document_processing", "document_extraction")),
            ProcessingJob.status == JobStatus.RUNNING.value,
            ProcessingJob.started_at.is_not(None),
            ProcessingJob.started_at < cutoff,
        )
        repository = JobRepository(session)
        for job in session.scalars(statement):
            attempt = None
            repository.mark_failed(
                job,
                attempt,
                "Processing was interrupted and did not finish.",
                error_code="interrupted",
            )
            document = session.get(Document, job.document_id) if job.document_id else None
            if job.attempt_count < 3:
                repository.requeue(job)
                existing = session.scalars(
                    select(DispatchOutbox).where(DispatchOutbox.job_id == job.id)
                ).one_or_none()
                if existing is None:
                    task_name = (
                        EXTRACT_TASK if job.job_type == "document_extraction" else PARSE_TASK
                    )
                    add_outbox(session, job, task_name=task_name)
                else:
                    existing.state = "PENDING"
                    existing.published_at = None
            elif document is not None and DocumentStatus(document.status) in {
                DocumentStatus.QUEUED,
                DocumentStatus.PROCESSING,
                DocumentStatus.EXTRACTING,
                DocumentStatus.VALIDATING,
            }:
                ensure_document_transition(DocumentStatus(document.status), DocumentStatus.FAILED)
                document.status = DocumentStatus.FAILED.value
                document.error_code = "interrupted"
                document.error_detail = "Processing was interrupted and did not finish."
            recovered += 1
    if recovered:
        publish_pending()
    return recovered
