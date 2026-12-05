"""Domain rules that do not depend on FastAPI or Celery."""

from app.domain.lifecycle import (
    DOCUMENT_TRANSITIONS,
    JOB_TRANSITIONS,
    DocumentStatus,
    InvalidStateTransition,
    JobStatus,
    ensure_document_transition,
    ensure_job_transition,
)

__all__ = [
    "DOCUMENT_TRANSITIONS",
    "JOB_TRANSITIONS",
    "DocumentStatus",
    "InvalidStateTransition",
    "JobStatus",
    "ensure_document_transition",
    "ensure_job_transition",
]
