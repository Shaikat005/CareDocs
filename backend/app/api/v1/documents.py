"""Authenticated document upload, inspection, and retry."""

from __future__ import annotations

import uuid
from collections.abc import Iterator

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.context import current_request_id
from app.core.exceptions import AppError
from app.db.session import get_db
from app.domain.lifecycle import DocumentStatus
from app.models.records import Document, User
from app.schemas.documents import (
    DocumentPage,
    DocumentStats,
    DocumentSummary,
    HistoryResponse,
    RetryResponse,
    SegmentPage,
    StatusResponse,
    UploadFileResult,
    UploadResponse,
)
from app.services.auth import get_current_user, require_csrf
from app.services.dispatch import publish_pending
from app.services.documents import (
    content_disposition,
    history_for,
    list_documents,
    owned_document,
    segments_for,
    stats_for,
    status_for,
    summary_for,
)
from app.services.ingestion import accept_uploads, retry_document
from app.services.rate_limit import enforce_rate_limit
from app.storage.local import LocalFileStorage

router = APIRouter(prefix="/documents", tags=["documents"])
_PREVIEWABLE = {"pdf", "jpeg", "png"}


def get_storage(settings: Settings = Depends(get_settings)) -> LocalFileStorage:
    return LocalFileStorage(settings.storage_root)


@router.get("/stats", response_model=DocumentStats)
def document_stats(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> DocumentStats:
    return stats_for(session, user.id)


@router.post("/upload", response_model=UploadResponse)
def upload_documents(
    request: Request,
    files: list[UploadFile] = File(default_factory=list),
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    storage: LocalFileStorage = Depends(get_storage),
) -> UploadResponse:
    del request
    enforce_rate_limit(
        settings,
        f"upload:{user.id}",
        limit=settings.upload_rate_limit,
        window_seconds=settings.upload_rate_window_seconds,
    )
    if not files:
        raise AppError("Choose at least one file.", code="empty_upload", status_code=400)
    correlation = current_request_id()
    correlation_id = uuid.UUID(correlation) if _is_uuid(correlation) else uuid.uuid4()
    outcomes = accept_uploads(
        session,
        storage,
        settings,
        owner_id=user.id,
        uploads=files,
        correlation_id=correlation_id,
    )
    session.commit()
    if any(outcome.accepted for outcome in outcomes):
        publish_pending()
    return UploadResponse(
        results=[
            UploadFileResult(
                filename=outcome.filename,
                accepted=outcome.accepted,
                code=outcome.code,
                message=outcome.message,
                document_id=outcome.document_id,
                status=outcome.status,
                duplicate_of_id=outcome.duplicate_of_id,
            )
            for outcome in outcomes
        ]
    )


@router.get("", response_model=DocumentPage)
def list_owned_documents(
    status: str | None = Query(default=None),
    file_format: str | None = Query(default=None),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> DocumentPage:
    if status is not None and status not in {item.value for item in DocumentStatus}:
        raise AppError(
            "That document status is not recognized.",
            code="invalid_filter",
            status_code=422,
        )
    items, total = list_documents(
        session,
        owner_id=user.id,
        status=status,
        file_format=file_format,
        limit=limit,
        offset=offset,
    )
    return DocumentPage(items=items, total=total, limit=limit, offset=offset)


@router.get("/{document_id}", response_model=DocumentSummary)
def get_document(
    document_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> DocumentSummary:
    document = _owned(session, user.id, document_id)
    return summary_for(session, document)


@router.get("/{document_id}/status", response_model=StatusResponse)
def get_status(
    document_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> StatusResponse:
    document = _owned(session, user.id, document_id)
    return status_for(session, document)


@router.get("/{document_id}/content", response_model=SegmentPage)
def get_content(
    document_id: uuid.UUID,
    limit: int = Query(default=10, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> SegmentPage:
    document = _owned(session, user.id, document_id)
    return segments_for(session, document.id, limit=limit, offset=offset)


@router.get("/{document_id}/history", response_model=HistoryResponse)
def get_history(
    document_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> HistoryResponse:
    document = _owned(session, user.id, document_id)
    return history_for(session, document.id)


@router.get("/{document_id}/file")
def download_file(
    document_id: uuid.UUID,
    inline: bool = Query(default=False),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
    storage: LocalFileStorage = Depends(get_storage),
) -> StreamingResponse:
    document = _owned(session, user.id, document_id)
    allow_inline = inline and document.file_format in _PREVIEWABLE
    handle = storage.open(document.storage_key)

    def chunks() -> Iterator[bytes]:
        try:
            while True:
                chunk = handle.read(1024 * 1024)
                if not chunk:
                    break
                yield chunk
        finally:
            handle.close()

    return StreamingResponse(
        chunks(),
        media_type=document.content_type or "application/octet-stream",
        headers={
            "Content-Disposition": content_disposition(
                document.original_filename, inline=allow_inline
            ),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.post("/{document_id}/retry", response_model=RetryResponse)
def retry(
    document_id: uuid.UUID,
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
    session: Session = Depends(get_db),
) -> RetryResponse:
    document = _owned(session, user.id, document_id)
    correlation = current_request_id()
    correlation_id = uuid.UUID(correlation) if _is_uuid(correlation) else uuid.uuid4()
    try:
        job = retry_document(session, document, correlation_id=correlation_id)
    except ValueError:
        raise AppError(
            "Only failed documents and documents that need review can be retried.",
            code="retry_not_allowed",
            status_code=409,
        ) from None
    session.commit()
    publish_pending()
    return RetryResponse(document_id=document.id, job_id=job.id, status=document.status)


def _owned(session: Session, owner_id: uuid.UUID, document_id: uuid.UUID) -> Document:
    document = owned_document(session, owner_id, document_id)
    if document is None:
        raise AppError("The document was not found.", code="not_found", status_code=404)
    return document


def _is_uuid(value: str | None) -> bool:
    if value is None:
        return False
    try:
        uuid.UUID(value)
    except ValueError:
        return False
    return True
