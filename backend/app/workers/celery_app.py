"""Celery application.

PostgreSQL remains the source of truth for job status. Redis only transports
messages. Results are not stored in the broker.
"""

from __future__ import annotations

from celery import Celery
from celery.signals import setup_logging

from app.core.config import get_settings
from app.core.logging import configure_logging

settings = get_settings()

celery_app = Celery("caredocs", broker=settings.broker_url())
celery_app.conf.update(
    task_ignore_result=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    worker_concurrency=settings.celery_worker_concurrency,
    task_soft_time_limit=settings.processing_task_soft_time_limit_seconds,
    task_time_limit=settings.processing_task_time_limit_seconds,
    task_default_queue="documents",
    task_routes={
        "caredocs.diagnostics.*": {"queue": "diagnostics"},
        "caredocs.documents.*": {"queue": "documents"},
    },
    beat_schedule={
        "dispatch-pending-jobs": {
            "task": "caredocs.documents.dispatch_pending",
            "schedule": 15.0,
            "options": {"queue": "documents"},
        },
        "recover-stale-jobs": {
            "task": "caredocs.documents.recover_stale",
            "schedule": 60.0,
            "options": {"queue": "documents"},
        },
        "resume-deferred-extraction": {
            "task": "caredocs.documents.resume_deferred",
            "schedule": 60.0,
            "options": {"queue": "documents"},
        },
    },
    broker_connection_retry_on_startup=True,
    broker_transport_options={"visibility_timeout": 7200},
    timezone="UTC",
    enable_utc=True,
    worker_hijack_root_logger=False,
)


@setup_logging.connect  # type: ignore[untyped-decorator]
def _configure_worker_logging(**_kwargs: object) -> None:
    configure_logging(get_settings().log_level)


# Imported after the app exists so task modules can register themselves.
from app.workers import diagnostic as diagnostic_tasks  # noqa: E402
from app.workers import documents as document_tasks  # noqa: E402

__all__ = ["celery_app", "diagnostic_tasks", "document_tasks"]
