"""Accept uploads, store bytes, and enqueue parsing jobs."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.domain.lifecycle import DocumentStatus, JobStatus, ensure_document_transition
from app.models.records import Document, ProcessingJob
from app.processing.detector import detect_file
from app.processing.exceptions import ProcessingError
from app.repositories.jobs import JobRepository
from app.services.dispatch import add_outbox
from app.storage.errors import StorageError, StorageLimitError
from app.storage.local import LocalFileStorage

_MEDIA_TYPES = {
    "pdf": "application/pdf",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "tiff": "image/tiff",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "xls": "application/vnd.ms-excel",
    "csv": "text/csv",
}


@dataclass(frozen=True)
class UploadOutcome:
    filename: str
    accepted: bool
    code: str
    message: str
    document_id: uuid.UUID | None = None
    status: str | None = None
    duplicate_of_id: uuid.UUID | None = None


def accept_uploads(
    session: Session,
    storage: LocalFileStorage,
    settings: Settings,
    *,
    owner_id: uuid.UUID,
    uploads: list[UploadFile],
    correlation_id: uuid.UUID,
) -> list[UploadOutcome]:
    if not uploads:
        return []
    if len(uploads) > settings.max_upload_files:
        return [
            UploadOutcome(
                filename=upload.filename or "unnamed",
                accepted=False,
                code="too_many_files",
                message=f"Upload at most {settings.max_upload_files} files at a time.",
            )
            for upload in uploads
        ]
    outcomes: list[UploadOutcome] = []
    for upload in uploads:
        outcomes.append(
            _accept_one(
                session,
                storage,
                settings,
                owner_id=owner_id,
                upload=upload,
                correlation_id=correlation_id,
            )
        )
    return outcomes


def _accept_one(
    session: Session,
    storage: LocalFileStorage,
    settings: Settings,
    *,
    owner_id: uuid.UUID,
    upload: UploadFile,
    correlation_id: uuid.UUID,
) -> UploadOutcome:
    filename = upload.filename or "unnamed"
    try:
        stored = storage.save_original(
            upload.file,
            original_filename=filename,
            max_bytes=settings.max_upload_bytes,
        )
    except StorageLimitError:
        return UploadOutcome(
            filename,
            False,
            "file_too_large",
            "The file exceeds the configured upload limit.",
        )
    except StorageError:
        return UploadOutcome(filename, False, "storage_failure", "The file could not be stored.")
    path = storage.resolve_key(stored.storage_key)
    try:
        kind = detect_file(
            path,
            stored.original_filename,
            byte_size=stored.byte_size,
            max_bytes=settings.max_upload_bytes,
            max_zip_bytes=settings.processing_max_zip_bytes,
            max_zip_ratio=settings.processing_max_zip_ratio,
        )
    except ProcessingError as exc:
        storage.delete(stored.storage_key)
        return UploadOutcome(filename, False, exc.code, exc.message)

    duplicate = session.scalars(
        select(Document)
        .where(Document.owner_id == owner_id, Document.sha256 == stored.sha256)
        .order_by(Document.created_at)
    ).first()
    document = Document(
        owner_id=owner_id,
        original_filename=stored.original_filename,
        file_format=kind.value,
        content_type=_MEDIA_TYPES[kind.value],
        byte_size=stored.byte_size,
        sha256=stored.sha256,
        storage_key=stored.storage_key,
        status=DocumentStatus.UPLOADED.value,
        duplicate_of_id=duplicate.id if duplicate is not None else None,
    )
    session.add(document)
    session.flush()
    ensure_document_transition(DocumentStatus.UPLOADED, DocumentStatus.QUEUED)
    document.status = DocumentStatus.QUEUED.value
    job = JobRepository(session).create_document_job(
        document_id=document.id,
        correlation_id=correlation_id,
    )
    session.flush()
    add_outbox(session, job)
    return UploadOutcome(
        filename=stored.original_filename,
        accepted=True,
        code="accepted",
        message="The document was stored and queued for parsing.",
        document_id=document.id,
        status=document.status,
        duplicate_of_id=document.duplicate_of_id,
    )


def retry_document(
    session: Session, document: Document, *, correlation_id: uuid.UUID
) -> ProcessingJob:
    active = session.scalars(
        select(ProcessingJob)
        .where(
            ProcessingJob.document_id == document.id,
            ProcessingJob.job_type == "document_processing",
            ProcessingJob.status.in_([JobStatus.QUEUED.value, JobStatus.RUNNING.value]),
        )
        .order_by(ProcessingJob.created_at.desc())
    ).first()
    if active is not None:
        return active
    current = DocumentStatus(document.status)
    if current not in {DocumentStatus.FAILED, DocumentStatus.NEEDS_REVIEW}:
        raise ValueError(current.value)
    ensure_document_transition(current, DocumentStatus.QUEUED)
    document.status = DocumentStatus.QUEUED.value
    document.error_code = None
    document.error_detail = None
    job = JobRepository(session).create_document_job(
        document_id=document.id,
        correlation_id=correlation_id,
    )
    session.flush()
    add_outbox(session, job)
    return job
