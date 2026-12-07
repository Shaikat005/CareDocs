"""Document ingestion and inspection responses."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class UploadFileResult(BaseModel):
    filename: str
    accepted: bool
    code: str
    message: str
    document_id: uuid.UUID | None = None
    status: str | None = None
    duplicate_of_id: uuid.UUID | None = None


class UploadResponse(BaseModel):
    results: list[UploadFileResult]


class DocumentSummary(BaseModel):
    id: uuid.UUID
    filename: str
    file_format: str
    content_type: str | None
    byte_size: int
    sha256: str
    status: str
    progress: int
    page_count: int | None
    sheet_count: int | None
    row_count: int | None
    warning_count: int
    error_code: str | None
    error_detail: str | None
    duplicate_of_id: uuid.UUID | None
    processor_version: str | None
    created_at: datetime
    parsed_at: datetime | None
    duration_seconds: float | None = None
    search_index_status: str = "pending"
    search_chunks: int = 0
    search_embeddings: int = 0


class DocumentPage(BaseModel):
    items: list[DocumentSummary]
    total: int
    limit: int
    offset: int


class DocumentStats(BaseModel):
    total: int
    queued: int
    processing: int
    parsed: int
    needs_review: int
    deferred: int = 0
    failed: int
    with_warnings: int
    recent: list[DocumentSummary]


class SegmentResponse(BaseModel):
    segment_key: str
    sequence: int
    content_type: str
    page_number: int | None
    frame_number: int | None
    sheet_name: str | None
    row_start: int | None
    row_end: int | None
    extraction_method: str
    text: str
    tables: list[object]
    source_references: list[object]
    ocr_mean_confidence: float | None
    warnings: list[object]
    preprocessing: str | None
    failed: bool


class SegmentPage(BaseModel):
    items: list[SegmentResponse]
    total: int
    limit: int
    offset: int


class AttemptResponse(BaseModel):
    attempt_number: int
    status: str
    error_detail: str | None
    worker_hostname: str | None
    started_at: datetime | None
    finished_at: datetime | None


class JobHistory(BaseModel):
    id: uuid.UUID
    job_type: str
    stage: str
    status: str
    progress: int
    attempt_count: int
    error_code: str | None
    error_detail: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    attempts: list[AttemptResponse]


class HistoryResponse(BaseModel):
    jobs: list[JobHistory]


class StatusResponse(BaseModel):
    document_id: uuid.UUID
    status: str
    progress: int
    error_code: str | None
    error_detail: str | None
    page_count: int | None
    sheet_count: int | None
    row_count: int | None
    warning_count: int


class RetryResponse(BaseModel):
    document_id: uuid.UUID
    job_id: uuid.UUID
    status: str = Field(description="Document status after the retry was accepted.")
