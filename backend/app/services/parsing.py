"""Run one document-processing job and persist segments as they are produced.

A retry starts from the first segment and upserts by segment key, so a repeated
delivery does not create duplicate rows. It does not resume at a byte offset.
Successful segments from an earlier attempt stay in place until that key is
written again.
"""

from __future__ import annotations

import logging
import socket
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from enum import StrEnum
from pathlib import Path

from celery.exceptions import SoftTimeLimitExceeded
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_session_factory, session_scope
from app.domain.lifecycle import DocumentStatus, JobStatus, ensure_document_transition
from app.models.records import Document, DocumentSegment, ProcessingAttempt
from app.processing.contracts import PROCESSOR_VERSION, ContentSegment
from app.processing.detector import FileKind
from app.processing.exceptions import (
    ProcessingError,
    ResourceLimitExceeded,
    UnsupportedDocument,
)
from app.processing.limits import ProcessingLimits
from app.processing.pipeline import iter_segments
from app.repositories.jobs import JobRepository
from app.storage.local import LocalFileStorage
from app.workers.errors import RecoverableError

logger = logging.getLogger(__name__)
_MAX_ATTEMPTS = 3


class JobResult(StrEnum):
    DONE = "done"
    RETRY = "retry"
    PERMANENT = "permanent"


def run_document_job(job_id: uuid.UUID) -> JobResult:
    settings = get_settings()
    storage = LocalFileStorage(settings.storage_root)
    limits = ProcessingLimits.from_settings(settings)
    session = get_session_factory()()
    try:
        repository = JobRepository(session)
        job = repository.lock(job_id)
        if job is None or job.document_id is None:
            return JobResult.PERMANENT
        if JobStatus(job.status) is JobStatus.SUCCEEDED:
            return JobResult.DONE
        attempt = repository.begin_attempt(job, worker_hostname=socket.gethostname())
        if attempt is None:
            return JobResult.DONE
        document = session.get(Document, job.document_id)
        if document is None:
            repository.mark_failed(
                job,
                attempt,
                "The document no longer exists.",
                error_code="not_found",
            )
            session.commit()
            return JobResult.PERMANENT
        _move(document, DocumentStatus.PROCESSING)
        document.error_code = None
        document.error_detail = None
        session.commit()

        path = storage.resolve_key(document.storage_key)
        segments = 0
        failed = 0
        warnings = 0
        pages = 0
        sheets = 0
        rows = 0
        if document.file_format is None:
            raise UnsupportedDocument("The document format is unknown.")
        for segment in iter_segments(path, FileKind(document.file_format), limits):
            _upsert_segment(session, document.id, segment)
            segments += 1
            warnings += len(segment.warnings)
            failed += int(segment.failed)
            if segment.content_type in {"page", "frame"}:
                pages += 1
            elif segment.content_type == "sheet":
                sheets += 1
            if segment.row_end:
                rows = max(rows, segment.row_end)
            total_units = segment.total_units or segments
            repository.set_progress(job, min(99, int(segment.sequence / max(total_units, 1) * 100)))
            session.commit()

        if segments == 0:
            raise ProcessingError("The document did not contain any readable content.")
        if failed and failed == segments:
            repository.mark_failed(
                job, attempt, "No content could be read.", error_code="unreadable_content"
            )
            _move(document, DocumentStatus.FAILED)
            document.error_code = "unreadable_content"
            document.error_detail = "No content could be read."
            session.commit()
            return JobResult.PERMANENT
        if failed:
            _move(document, DocumentStatus.NEEDS_REVIEW)
        else:
            _move(document, DocumentStatus.PARSED)
        document.page_count = pages or None
        document.sheet_count = sheets or None
        document.row_count = rows or None
        document.warning_count = warnings
        document.processor_version = PROCESSOR_VERSION
        document.parsed_at = datetime.now(UTC)
        document.error_code = None
        document.error_detail = None
        repository.mark_succeeded(job, attempt)
        from app.services.invoice_pipeline import schedule_extraction

        schedule_extraction(session, document, job.correlation_id)
        session.commit()
        return JobResult.DONE
    except SoftTimeLimitExceeded:
        session.rollback()
        return _persist_failure(
            job_id,
            ResourceLimitExceeded("Processing exceeded the configured time limit."),
        )
    except ProcessingError as exc:
        session.rollback()
        return _persist_failure(job_id, exc)
    except Exception as exc:
        session.rollback()
        logger.exception(
            "document parse failed",
            extra={"job_id": str(job_id), "error_type": type(exc).__name__},
        )
        return _persist_failure(
            job_id,
            RecoverableError("The document could not be processed."),
        )
    finally:
        session.close()


def _persist_failure(job_id: uuid.UUID, exc: Exception) -> JobResult:
    code = (
        exc.code if isinstance(exc, ProcessingError) else getattr(exc, "code", "processing_error")
    )
    message = (
        exc.message
        if isinstance(exc, ProcessingError)
        else getattr(exc, "message", "The document could not be processed.")
    )
    retryable = bool(getattr(exc, "retryable", False))
    with session_scope() as session:
        repository = JobRepository(session)
        job = repository.lock(job_id)
        if job is None:
            return JobResult.PERMANENT
        if JobStatus(job.status) is JobStatus.SUCCEEDED:
            return JobResult.DONE
        attempt = _latest_attempt(session, job.id)
        if (
            retryable
            and job.attempt_count < _MAX_ATTEMPTS
            and JobStatus(job.status) is not JobStatus.QUEUED
        ):
            repository.mark_failed(job, attempt, message, error_code=code)
            repository.requeue(job)
            return JobResult.RETRY
        if JobStatus(job.status) is not JobStatus.FAILED:
            repository.mark_failed(job, attempt, message, error_code=code)
        document = session.get(Document, job.document_id) if job.document_id else None
        if document is not None and DocumentStatus(document.status) in {
            DocumentStatus.QUEUED,
            DocumentStatus.PROCESSING,
            DocumentStatus.EXTRACTING,
            DocumentStatus.VALIDATING,
        }:
            _move(document, DocumentStatus.FAILED)
            document.error_code = code
            document.error_detail = message
        return JobResult.PERMANENT


def _upsert_segment(session: Session, document_id: uuid.UUID, segment: ContentSegment) -> None:
    confidence = None
    if segment.ocr_mean_confidence is not None:
        confidence = Decimal(f"{segment.ocr_mean_confidence:.2f}")
    values = {
        "id": uuid.uuid4(),
        "document_id": document_id,
        "segment_key": segment.segment_key,
        "sequence": segment.sequence,
        "content_type": segment.content_type,
        "page_number": segment.page_number,
        "frame_number": segment.frame_number,
        "sheet_name": segment.sheet_name,
        "row_start": segment.row_start,
        "row_end": segment.row_end,
        "extraction_method": segment.extraction_method,
        "text": segment.text,
        "tables": [table.model_dump() for table in segment.tables],
        "source_references": [reference.model_dump() for reference in segment.source_references],
        "ocr_mean_confidence": confidence,
        "warnings": segment.warnings,
        "preprocessing": segment.preprocessing,
        "failed": segment.failed,
    }
    statement = insert(DocumentSegment).values(values)
    excluded = statement.excluded
    update = {
        column: getattr(excluded, column)
        for column in values
        if column not in {"id", "document_id", "segment_key"}
    }
    session.execute(
        statement.on_conflict_do_update(constraint="uq_document_segments_key", set_=update)
    )


def _move(document: Document, proposed: DocumentStatus) -> None:
    current = DocumentStatus(document.status)
    if current is proposed:
        return
    ensure_document_transition(current, proposed)
    document.status = proposed.value


def _latest_attempt(session: Session, job_id: uuid.UUID) -> ProcessingAttempt | None:
    from sqlalchemy import select

    statement = (
        select(ProcessingAttempt)
        .where(ProcessingAttempt.job_id == job_id)
        .order_by(ProcessingAttempt.attempt_number.desc())
    )
    return session.scalars(statement).first()


def resolve_path(storage_key: str) -> Path:
    return LocalFileStorage(get_settings().storage_root).resolve_key(storage_key)
