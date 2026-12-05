"""Application errors with stable API codes."""

from __future__ import annotations


class AppError(Exception):
    """An error that can be rendered as a consistent API response."""

    def __init__(self, message: str, *, code: str, status_code: int) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


class TaskPublishError(AppError):
    """The database row was stored, but the broker did not accept the task."""

    def __init__(self, job_id: str) -> None:
        self.job_id = job_id
        super().__init__(
            "The task could not be published to the broker.",
            code="task_publish_failed",
            status_code=503,
        )
