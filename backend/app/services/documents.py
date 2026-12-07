"""Read document metadata, segments, and history for one owner."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.lifecycle import DocumentStatus
from app.models.reconciliation import DocumentChunk
from app.models.records import Document, DocumentSegment, ProcessingAttempt, ProcessingJob
from app.schemas.documents import (
    AttemptResponse,
    DocumentStats,
    DocumentSummary,
    HistoryResponse,
    JobHistory,
    SegmentPage,
    SegmentResponse,
    StatusResponse,
)

_QUEUED = {DocumentStatus.UPLOADED.value, DocumentStatus.QUEUED.value}
_PROCESSING = {DocumentStatus.PROCESSING.value}
_INDEX_READY = {
    DocumentStatus.VALIDATED.value,
    DocumentStatus.NEEDS_REVIEW.value,
    DocumentStatus.COMPLETED.value,
}


def _search_index(session: Session, document: Document) -> tuple[str, int, int]:
    row = session.execute(
        select(
            func.count(DocumentChunk.id),
            func.count(DocumentChunk.embedding),
        ).where(DocumentChunk.document_id == document.id)
    ).one()
    chunk_count = int(row[0])
    embedding_count = int(row[1])
    if embedding_count > 0:
        return "ready", chunk_count, embedding_count
    if document.status in _INDEX_READY or chunk_count > 0:
        return "failed", chunk_count, embedding_count
    return "pending", chunk_count, embedding_count


def summary_for(session: Session, document: Document) -> DocumentSummary:
    job = _latest_job(session, document.id)
    duration = None
    progress = 0
    if job is not None:
        progress = job.progress
        if job.started_at and job.finished_at:
            duration = (job.finished_at - job.started_at).total_seconds()
    index_status, chunk_count, embedding_count = _search_index(session, document)
    return DocumentSummary(
        id=document.id,
        filename=document.original_filename,
        file_format=document.file_format or "unknown",
        content_type=document.content_type,
        byte_size=document.byte_size,
        sha256=document.sha256,
        status=document.status,
        progress=progress,
        page_count=document.page_count,
        sheet_count=document.sheet_count,
        row_count=document.row_count,
        warning_count=document.warning_count,
        error_code=document.error_code,
        error_detail=document.error_detail,
        duplicate_of_id=document.duplicate_of_id,
        processor_version=document.processor_version,
        created_at=document.created_at,
        parsed_at=document.parsed_at,
        duration_seconds=duration,
        search_index_status=index_status,
        search_chunks=chunk_count,
        search_embeddings=embedding_count,
    )


def list_documents(
    session: Session,
    *,
    owner_id: uuid.UUID,
    status: str | None,
    file_format: str | None,
    limit: int,
    offset: int,
) -> tuple[list[DocumentSummary], int]:
    filters = [Document.owner_id == owner_id, Document.quarantined.is_(False)]
    if status:
        filters.append(Document.status == status)
    if file_format:
        filters.append(Document.file_format == file_format)
    total = session.scalar(select(func.count()).select_from(Document).where(*filters)) or 0
    statement = (
        select(Document)
        .where(*filters)
        .order_by(Document.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    items = [summary_for(session, document) for document in session.scalars(statement)]
    return items, int(total)


def stats_for(session: Session, owner_id: uuid.UUID) -> DocumentStats:
    rows = session.execute(
        select(Document.status, func.count())
        .where(Document.owner_id == owner_id, Document.quarantined.is_(False))
        .group_by(Document.status)
    ).all()
    counts = {status: int(count) for status, count in rows}
    total = sum(counts.values())
    with_warnings = (
        session.scalar(
            select(func.count())
            .select_from(Document)
            .where(
                Document.owner_id == owner_id,
                Document.quarantined.is_(False),
                Document.warning_count > 0,
            )
        )
        or 0
    )
    recent_rows = session.scalars(
        select(Document)
        .where(Document.owner_id == owner_id, Document.quarantined.is_(False))
        .order_by(Document.created_at.desc())
        .limit(5)
    )
    return DocumentStats(
        total=total,
        queued=sum(counts.get(status, 0) for status in _QUEUED),
        processing=sum(counts.get(status, 0) for status in _PROCESSING),
        parsed=counts.get(DocumentStatus.PARSED.value, 0),
        needs_review=counts.get(DocumentStatus.NEEDS_REVIEW.value, 0),
        deferred=counts.get(DocumentStatus.DEFERRED_QUOTA.value, 0),
        failed=counts.get(DocumentStatus.FAILED.value, 0),
        with_warnings=int(with_warnings),
        recent=[summary_for(session, document) for document in recent_rows],
    )


def owned_document(
    session: Session, owner_id: uuid.UUID, document_id: uuid.UUID
) -> Document | None:
    document = session.get(Document, document_id)
    if document is None or document.owner_id != owner_id or document.quarantined:
        return None
    return document


def status_for(session: Session, document: Document) -> StatusResponse:
    job = _latest_job(session, document.id)
    return StatusResponse(
        document_id=document.id,
        status=document.status,
        progress=job.progress if job is not None else 0,
        error_code=document.error_code,
        error_detail=document.error_detail,
        page_count=document.page_count,
        sheet_count=document.sheet_count,
        row_count=document.row_count,
        warning_count=document.warning_count,
    )


def segments_for(
    session: Session, document_id: uuid.UUID, *, limit: int, offset: int
) -> SegmentPage:
    total = (
        session.scalar(
            select(func.count())
            .select_from(DocumentSegment)
            .where(DocumentSegment.document_id == document_id)
        )
        or 0
    )
    rows = session.scalars(
        select(DocumentSegment)
        .where(DocumentSegment.document_id == document_id)
        .order_by(DocumentSegment.sequence)
        .limit(limit)
        .offset(offset)
    )
    items = [
        SegmentResponse(
            segment_key=row.segment_key,
            sequence=row.sequence,
            content_type=row.content_type,
            page_number=row.page_number,
            frame_number=row.frame_number,
            sheet_name=row.sheet_name,
            row_start=row.row_start,
            row_end=row.row_end,
            extraction_method=row.extraction_method,
            text=row.text,
            tables=list(row.tables),
            source_references=list(row.source_references),
            ocr_mean_confidence=float(row.ocr_mean_confidence)
            if row.ocr_mean_confidence is not None
            else None,
            warnings=list(row.warnings),
            preprocessing=row.preprocessing,
            failed=row.failed,
        )
        for row in rows
    ]
    return SegmentPage(items=items, total=int(total), limit=limit, offset=offset)


_STAGE_LABELS = {
    "document_processing": "Parsing",
    "document_extraction": "Invoice extraction",
    "diagnostic": "Diagnostic",
}


def history_for(session: Session, document_id: uuid.UUID) -> HistoryResponse:
    jobs = session.scalars(
        select(ProcessingJob)
        .where(ProcessingJob.document_id == document_id)
        .order_by(ProcessingJob.created_at)
    )
    payload: list[JobHistory] = []
    for job in jobs:
        attempts = session.scalars(
            select(ProcessingAttempt)
            .where(ProcessingAttempt.job_id == job.id)
            .order_by(ProcessingAttempt.attempt_number)
        )
        payload.append(
            JobHistory(
                id=job.id,
                job_type=job.job_type,
                stage=_STAGE_LABELS.get(job.job_type, job.job_type),
                status=job.status,
                progress=job.progress,
                attempt_count=job.attempt_count,
                error_code=job.error_code,
                error_detail=job.error_detail,
                created_at=job.created_at,
                started_at=job.started_at,
                finished_at=job.finished_at,
                attempts=[
                    AttemptResponse(
                        attempt_number=attempt.attempt_number,
                        status=attempt.status,
                        error_detail=attempt.error_detail,
                        worker_hostname=attempt.worker_hostname,
                        started_at=attempt.started_at,
                        finished_at=attempt.finished_at,
                    )
                    for attempt in attempts
                ],
            )
        )
    return HistoryResponse(jobs=payload)


def _latest_job(session: Session, document_id: uuid.UUID) -> ProcessingJob | None:
    return session.scalars(
        select(ProcessingJob)
        .where(
            ProcessingJob.document_id == document_id,
            ProcessingJob.job_type == "document_processing",
        )
        .order_by(ProcessingJob.created_at.desc())
    ).first()


def content_disposition(filename: str, *, inline: bool) -> str:
    cleaned = filename.replace("\r", "").replace("\n", "").replace('"', "")
    fallback = (
        "".join(character if 32 <= ord(character) < 127 else "_" for character in cleaned)
        or "document"
    )
    encoded = filename.encode("utf-8")
    quoted = "".join(f"%{byte:02X}" for byte in encoded)
    disposition = "inline" if inline else "attachment"
    return f"{disposition}; filename=\"{fallback}\"; filename*=UTF-8''{quoted}"
