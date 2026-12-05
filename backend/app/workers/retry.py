"""Retry decisions shared by worker tasks."""

from __future__ import annotations

from app.workers.errors import RecoverableError


def should_retry(exc: BaseException, *, retries: int, max_retries: int) -> bool:
    """Return whether Celery should schedule another attempt.

    ``retries`` is the number of retries already performed. Execution is
    at-least-once: a retry can run the task body again after a worker crash.
    """
    return isinstance(exc, RecoverableError) and retries < max_retries
