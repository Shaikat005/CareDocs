"""Document and job state transitions."""

import pytest

from app.domain.lifecycle import (
    DOCUMENT_TRANSITIONS,
    JOB_TRANSITIONS,
    DocumentStatus,
    InvalidStateTransition,
    JobStatus,
    ensure_document_transition,
    ensure_job_transition,
)
from app.workers.errors import DiagnosticFailure, RecoverableError
from app.workers.retry import should_retry


def test_every_document_status_has_a_transition_entry() -> None:
    assert set(DOCUMENT_TRANSITIONS) == set(DocumentStatus)


def test_legal_document_transitions_are_accepted() -> None:
    for current, targets in DOCUMENT_TRANSITIONS.items():
        for target in targets:
            ensure_document_transition(current, target)


def test_completed_documents_do_not_reopen() -> None:
    with pytest.raises(InvalidStateTransition):
        ensure_document_transition(DocumentStatus.COMPLETED, DocumentStatus.QUEUED)


def test_job_status_is_distinct_from_document_status() -> None:
    assert JobStatus.RUNNING.value not in {status.value for status in DocumentStatus}
    assert DocumentStatus.EXTRACTING.value not in {status.value for status in JobStatus}


def test_failed_jobs_can_be_queued_again() -> None:
    ensure_job_transition(JobStatus.FAILED, JobStatus.QUEUED)


def test_succeeded_jobs_are_terminal() -> None:
    with pytest.raises(InvalidStateTransition):
        ensure_job_transition(JobStatus.SUCCEEDED, JobStatus.RUNNING)
    assert JOB_TRANSITIONS[JobStatus.SUCCEEDED] == frozenset()


def test_retry_policy_only_applies_to_recoverable_errors() -> None:
    assert should_retry(RecoverableError("temporary"), retries=0, max_retries=3) is True
    assert should_retry(RecoverableError("temporary"), retries=3, max_retries=3) is False
    assert should_retry(DiagnosticFailure("stop"), retries=0, max_retries=3) is False
