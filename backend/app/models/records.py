"""Implemented persistence models.

Only document metadata and processing history are mapped in this foundation.
Invoice, validation, embedding, and reconciliation tables are specified in
``docs/database_schema.md`` and will be added with their feature migrations.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy import (
    text as sql_text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.domain.lifecycle import DocumentStatus, JobStatus

_DOCUMENT_STATUS_SQL = ", ".join(f"'{status.value}'" for status in DocumentStatus)
_JOB_STATUS_SQL = ", ".join(f"'{status.value}'" for status in JobStatus)
_JOB_TYPES = ("diagnostic", "document_processing", "document_extraction")
_JOB_TYPE_SQL = ", ".join(f"'{job_type}'" for job_type in _JOB_TYPES)
_FILE_FORMATS = ("pdf", "jpeg", "png", "tiff", "xlsx", "xls", "csv")
_FILE_FORMAT_SQL = ", ".join(f"'{file_format}'" for file_format in _FILE_FORMATS)


class Document(Base):
    """Metadata for one stored original file. Bytes live outside PostgreSQL."""

    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint(
            f"status IN ({_DOCUMENT_STATUS_SQL})",
            name="ck_documents_status",
        ),
        CheckConstraint("byte_size >= 0", name="ck_documents_byte_size"),
        CheckConstraint("char_length(sha256) = 64", name="ck_documents_sha256"),
        CheckConstraint(f"file_format IN ({_FILE_FORMAT_SQL})", name="ck_documents_file_format"),
        CheckConstraint("warning_count >= 0", name="ck_documents_warning_count"),
        Index("ix_documents_status_created_at", "status", "created_at"),
        Index("ix_documents_owner_created_at", "owner_id", "created_at"),
        Index("ix_documents_owner_sha256", "owner_id", "sha256"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    quarantined: Mapped[bool] = mapped_column(
        nullable=False, default=False, server_default=sql_text("false")
    )
    original_filename: Mapped[str] = mapped_column(String(512), nullable=False)
    file_format: Mapped[str | None] = mapped_column(String(16), nullable=True)
    content_type: Mapped[str | None] = mapped_column(String(255), nullable=True)
    byte_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(1024), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=DocumentStatus.UPLOADED.value,
        server_default=sql_text("'UPLOADED'"),
    )
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sheet_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    row_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    warning_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=sql_text("0")
    )
    duplicate_of_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("documents.id"), nullable=True
    )
    processor_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    parsed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    jobs: Mapped[list[ProcessingJob]] = relationship(back_populates="document")
    segments: Mapped[list[DocumentSegment]] = relationship(
        back_populates="document",
        cascade="all, delete-orphan",
    )


class ProcessingJob(Base):
    """One logical background job. Status here is not document status."""

    __tablename__ = "processing_jobs"
    __table_args__ = (
        CheckConstraint(f"status IN ({_JOB_STATUS_SQL})", name="ck_processing_jobs_status"),
        CheckConstraint(f"job_type IN ({_JOB_TYPE_SQL})", name="ck_processing_jobs_job_type"),
        CheckConstraint(
            "progress >= 0 AND progress <= 100",
            name="ck_processing_jobs_progress",
        ),
        CheckConstraint("attempt_count >= 0", name="ck_processing_jobs_attempt_count"),
        Index("ix_processing_jobs_status", "status"),
        Index("ix_processing_jobs_document_id", "document_id"),
        Index("ix_processing_jobs_correlation_id", "correlation_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=True,
    )
    job_type: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=JobStatus.QUEUED.value,
        server_default=sql_text("'QUEUED'"),
    )
    idempotency_key: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    correlation_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    celery_task_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    progress: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=sql_text("0")
    )
    attempt_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=sql_text("0")
    )
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    document: Mapped[Document | None] = relationship(back_populates="jobs")
    attempts: Mapped[list[ProcessingAttempt]] = relationship(
        back_populates="job",
        cascade="all, delete-orphan",
    )


class ProcessingAttempt(Base):
    """One execution of a job. Redelivery and retries append rows; they do not erase history."""

    __tablename__ = "processing_attempts"
    __table_args__ = (
        CheckConstraint(f"status IN ({_JOB_STATUS_SQL})", name="ck_processing_attempts_status"),
        CheckConstraint("attempt_number >= 1", name="ck_processing_attempts_attempt_number"),
        Index("uq_processing_attempts_job_number", "job_id", "attempt_number", unique=True),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    job_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("processing_jobs.id", ondelete="CASCADE"),
        nullable=False,
    )
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    error_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    worker_hostname: Mapped[str | None] = mapped_column(String(255), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    job: Mapped[ProcessingJob] = relationship(back_populates="attempts")


class User(Base):
    """An account that owns documents. There is one role: the owner of a document."""

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(320), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    sessions: Mapped[list[UserSession]] = relationship(back_populates="user")


class UserSession(Base):
    """A revocable login. The cookie stores the raw token; the database stores its hash."""

    __tablename__ = "user_sessions"
    __table_args__ = (Index("ix_user_sessions_user_id", "user_id"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    csrf_token: Mapped[str] = mapped_column(String(128), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    user: Mapped[User] = relationship(back_populates="sessions")


class DocumentSegment(Base):
    """One persisted page, frame, sheet, or CSV batch.

    Repeating a task upserts the same segment key instead of inserting a duplicate.
    """

    __tablename__ = "document_segments"
    __table_args__ = (
        CheckConstraint("sequence >= 1", name="ck_document_segments_sequence"),
        UniqueConstraint("document_id", "segment_key", name="uq_document_segments_key"),
        Index("ix_document_segments_document_sequence", "document_id", "sequence"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    segment_key: Mapped[str] = mapped_column(String(255), nullable=False)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    content_type: Mapped[str] = mapped_column(String(32), nullable=False)
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    frame_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sheet_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    row_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    row_end: Mapped[int | None] = mapped_column(Integer, nullable=True)
    extraction_method: Mapped[str] = mapped_column(String(32), nullable=False)
    text: Mapped[str] = mapped_column(
        Text, nullable=False, default="", server_default=sql_text("''")
    )
    tables: Mapped[list[object]] = mapped_column(JSONB, nullable=False, default=list)
    source_references: Mapped[list[object]] = mapped_column(JSONB, nullable=False, default=list)
    ocr_mean_confidence: Mapped[float | None] = mapped_column(Numeric(5, 2), nullable=True)
    warnings: Mapped[list[object]] = mapped_column(JSONB, nullable=False, default=list)
    preprocessing: Mapped[str | None] = mapped_column(String(255), nullable=True)
    failed: Mapped[bool] = mapped_column(
        nullable=False, default=False, server_default=sql_text("false")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    document: Mapped[Document] = relationship(back_populates="segments")


class DispatchOutbox(Base):
    """A job that still needs to be published to Redis.

    The row is committed with the job. A failed publish leaves it pending so a
    later sweep can retry. This is at-least-once delivery, not exactly-once.
    """

    __tablename__ = "dispatch_outbox"
    __table_args__ = (
        CheckConstraint(
            "state IN ('PENDING', 'PUBLISHED')",
            name="ck_dispatch_outbox_state",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    job_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("processing_jobs.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    task_name: Mapped[str] = mapped_column(String(255), nullable=False)
    queue_name: Mapped[str] = mapped_column(String(64), nullable=False)
    state: Mapped[str] = mapped_column(
        String(16), nullable=False, default="PENDING", server_default=sql_text("'PENDING'")
    )
    attempt_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=sql_text("0")
    )
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
