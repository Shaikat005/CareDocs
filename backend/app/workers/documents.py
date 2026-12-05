"""Parse stored documents.

These tasks extract text and tables. They do not extract invoice fields, and a
successful run marks the document PARSED rather than COMPLETED.
"""

from __future__ import annotations

import uuid

from celery import Task

from app.services.parsing import JobResult, run_document_job
from app.workers.celery_app import celery_app


@celery_app.task(  # type: ignore[untyped-decorator]
    name="caredocs.documents.parse",
    bind=True,
    max_retries=2,
    autoretry_for=(),
)
def parse_document(self: Task, job_id: str) -> None:
    result = run_document_job(uuid.UUID(job_id))
    if result is JobResult.DONE:
        from app.services.dispatch import publish_pending

        publish_pending()
    if result is JobResult.RETRY:
        countdown = min(60, 2 ** int(self.request.retries))
        raise self.retry(countdown=countdown, max_retries=2)


@celery_app.task(  # type: ignore[untyped-decorator]
    name="caredocs.documents.extract",
    bind=True,
    max_retries=2,
    autoretry_for=(),
)
def extract_document(self: Task, job_id: str) -> None:
    from app.services.invoice_pipeline import run_extraction_job

    result = run_extraction_job(uuid.UUID(job_id))
    if result is JobResult.RETRY:
        countdown = min(60, 2 ** int(self.request.retries))
        raise self.retry(countdown=countdown, max_retries=2)


@celery_app.task(name="caredocs.documents.dispatch_pending")  # type: ignore[untyped-decorator]
def dispatch_pending() -> None:
    from app.services.dispatch import publish_pending

    publish_pending()


@celery_app.task(name="caredocs.documents.recover_stale")  # type: ignore[untyped-decorator]
def recover_stale() -> None:
    from app.services.dispatch import recover_stale_jobs

    recover_stale_jobs()


@celery_app.task(name="caredocs.documents.resume_deferred")  # type: ignore[untyped-decorator]
def resume_deferred() -> None:
    from app.services.invoice_pipeline import resume_deferred_extractions

    resume_deferred_extractions()
