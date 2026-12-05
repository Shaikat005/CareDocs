"""Document and job state machines.

Document status describes the business pipeline for one uploaded file.
Job status describes a single unit of background work and is not the same
value set. A document can outlive many job attempts.
"""

from __future__ import annotations

from enum import StrEnum


class DocumentStatus(StrEnum):
    UPLOADED = "UPLOADED"
    QUEUED = "QUEUED"
    PROCESSING = "PROCESSING"
    # Raw parsing finished. AI extraction, validation, and indexing have not run.
    PARSED = "PARSED"
    EXTRACTING = "EXTRACTING"
    VALIDATING = "VALIDATING"
    INDEXING = "INDEXING"
    # Validation finished. Search indexing has not run, so this is not COMPLETED.
    VALIDATED = "VALIDATED"
    COMPLETED = "COMPLETED"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    # Provider quota or availability delayed extraction. This is not a financial finding.
    DEFERRED_QUOTA = "DEFERRED_QUOTA"
    FAILED = "FAILED"


class JobStatus(StrEnum):
    """Status of a processing job or one attempt of that job."""

    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"


DOCUMENT_TRANSITIONS: dict[DocumentStatus, frozenset[DocumentStatus]] = {
    DocumentStatus.UPLOADED: frozenset({DocumentStatus.QUEUED, DocumentStatus.FAILED}),
    DocumentStatus.QUEUED: frozenset({DocumentStatus.PROCESSING, DocumentStatus.FAILED}),
    DocumentStatus.PROCESSING: frozenset(
        {DocumentStatus.PARSED, DocumentStatus.NEEDS_REVIEW, DocumentStatus.FAILED}
    ),
    DocumentStatus.PARSED: frozenset({DocumentStatus.EXTRACTING, DocumentStatus.FAILED}),
    DocumentStatus.EXTRACTING: frozenset(
        {
            DocumentStatus.VALIDATING,
            DocumentStatus.NEEDS_REVIEW,
            DocumentStatus.DEFERRED_QUOTA,
            DocumentStatus.FAILED,
        }
    ),
    DocumentStatus.DEFERRED_QUOTA: frozenset(
        {DocumentStatus.EXTRACTING, DocumentStatus.FAILED}
    ),
    DocumentStatus.VALIDATING: frozenset(
        {DocumentStatus.VALIDATED, DocumentStatus.NEEDS_REVIEW, DocumentStatus.FAILED}
    ),
    DocumentStatus.VALIDATED: frozenset(
        {DocumentStatus.INDEXING, DocumentStatus.NEEDS_REVIEW, DocumentStatus.FAILED}
    ),
    DocumentStatus.INDEXING: frozenset({DocumentStatus.COMPLETED, DocumentStatus.FAILED}),
    DocumentStatus.NEEDS_REVIEW: frozenset(
        {
            DocumentStatus.QUEUED,
            DocumentStatus.EXTRACTING,
            DocumentStatus.VALIDATING,
            DocumentStatus.VALIDATED,
            DocumentStatus.FAILED,
        }
    ),
    DocumentStatus.FAILED: frozenset({DocumentStatus.QUEUED}),
    DocumentStatus.COMPLETED: frozenset(),
}

JOB_TRANSITIONS: dict[JobStatus, frozenset[JobStatus]] = {
    JobStatus.QUEUED: frozenset({JobStatus.RUNNING, JobStatus.FAILED}),
    JobStatus.RUNNING: frozenset({JobStatus.SUCCEEDED, JobStatus.FAILED}),
    JobStatus.FAILED: frozenset({JobStatus.QUEUED}),
    JobStatus.SUCCEEDED: frozenset(),
}


class InvalidStateTransition(Exception):
    """The requested status change is not part of the lifecycle."""

    def __init__(self, current: StrEnum, proposed: StrEnum) -> None:
        self.current = current
        self.proposed = proposed
        super().__init__(f"Cannot transition from {current.value} to {proposed.value}")


def ensure_document_transition(current: DocumentStatus, proposed: DocumentStatus) -> None:
    if proposed not in DOCUMENT_TRANSITIONS[current]:
        raise InvalidStateTransition(current, proposed)


def ensure_job_transition(current: JobStatus, proposed: JobStatus) -> None:
    if proposed not in JOB_TRANSITIONS[current]:
        raise InvalidStateTransition(current, proposed)
