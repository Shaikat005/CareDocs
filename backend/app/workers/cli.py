"""Command-line runner for the infrastructure diagnostic.

Requires a running Celery worker and reachable PostgreSQL and Redis.
"""

from __future__ import annotations

import argparse
import json
import sys

from app.core.exceptions import TaskPublishError
from app.domain.lifecycle import JobStatus
from app.services.diagnostics import submit_diagnostic, wait_for_job


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Submit the CareDocs infrastructure diagnostic. "
            "This checks Redis, Celery, and PostgreSQL. It does not process documents."
        )
    )
    parser.add_argument(
        "--fail",
        action="store_true",
        help="Run the failure diagnostic and expect the error to be stored",
    )
    parser.add_argument(
        "--timeout", type=float, default=30.0, help="Seconds to wait for a terminal job state"
    )
    args = parser.parse_args(argv)

    try:
        job_id = submit_diagnostic(should_fail=args.fail)
    except TaskPublishError as exc:
        _print(
            {
                "diagnostic": "infrastructure",
                "outcome": "publish_failed",
                "job_id": exc.job_id,
                "processes_documents": False,
            }
        )
        return 1

    job = wait_for_job(job_id, timeout_seconds=args.timeout)
    timed_out = job.status not in {JobStatus.SUCCEEDED.value, JobStatus.FAILED.value}
    if timed_out:
        outcome = "timed_out"
        ok = False
    elif args.fail:
        ok = job.status == JobStatus.FAILED.value and bool(job.error_detail)
        outcome = "failure_recorded" if ok else "unexpected"
    else:
        ok = job.status == JobStatus.SUCCEEDED.value
        outcome = "succeeded" if ok else "unexpected"

    _print(
        {
            "diagnostic": "infrastructure",
            "outcome": outcome,
            "job_id": str(job.id),
            "status": job.status,
            "error_detail": job.error_detail,
            "attempt_count": job.attempt_count,
            "processes_documents": False,
        }
    )
    if timed_out:
        return 2
    return 0 if ok else 1


def _print(payload: dict[str, object]) -> None:
    sys.stdout.write(json.dumps(payload) + "\n")


if __name__ == "__main__":
    raise SystemExit(main())
