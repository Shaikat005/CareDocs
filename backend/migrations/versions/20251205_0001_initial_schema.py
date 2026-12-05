"""Initial document metadata and processing job tables.

Revision ID: 0001_initial
Revises:
Create Date: 2025-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001_initial"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_DOCUMENT_STATUSES = (
    "UPLOADED",
    "QUEUED",
    "PROCESSING",
    "EXTRACTING",
    "VALIDATING",
    "INDEXING",
    "COMPLETED",
    "NEEDS_REVIEW",
    "FAILED",
)
_JOB_STATUSES = ("QUEUED", "RUNNING", "SUCCEEDED", "FAILED")
_JOB_TYPES = ("diagnostic", "document_processing")


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute(
        """
        CREATE OR REPLACE FUNCTION caredocs_set_updated_at()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            NEW.updated_at = now();
            RETURN NEW;
        END;
        $$;
        """
    )
    op.create_table(
        "documents",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("original_filename", sa.String(length=512), nullable=False),
        sa.Column("content_type", sa.String(length=255), nullable=True),
        sa.Column("byte_size", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("storage_key", sa.String(length=1024), nullable=False),
        sa.Column(
            "status", sa.String(length=32), server_default=sa.text("'UPLOADED'"), nullable=False
        ),
        sa.Column("page_count", sa.Integer(), nullable=True),
        sa.Column("error_detail", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            f"status IN ({_sql_list(_DOCUMENT_STATUSES)})", name="ck_documents_status"
        ),
        sa.CheckConstraint("byte_size >= 0", name="ck_documents_byte_size"),
        sa.CheckConstraint("char_length(sha256) = 64", name="ck_documents_sha256"),
        sa.UniqueConstraint("storage_key", name="uq_documents_storage_key"),
        comment="Original document metadata. File bytes are stored outside PostgreSQL.",
    )
    op.create_index("ix_documents_status_created_at", "documents", ["status", "created_at"])
    op.create_index("ix_documents_sha256", "documents", ["sha256"])
    op.execute(
        """
        CREATE TRIGGER trg_documents_set_updated_at
        BEFORE UPDATE ON documents
        FOR EACH ROW
        EXECUTE FUNCTION caredocs_set_updated_at();
        """
    )

    op.create_table(
        "processing_jobs",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=True),
        sa.Column("job_type", sa.String(length=64), nullable=False),
        sa.Column(
            "status", sa.String(length=32), server_default=sa.text("'QUEUED'"), nullable=False
        ),
        sa.Column("idempotency_key", sa.String(length=255), nullable=False),
        sa.Column("correlation_id", sa.Uuid(), nullable=False),
        sa.Column("celery_task_id", sa.String(length=255), nullable=True),
        sa.Column("progress", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("attempt_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("error_detail", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            f"status IN ({_sql_list(_JOB_STATUSES)})", name="ck_processing_jobs_status"
        ),
        sa.CheckConstraint(
            f"job_type IN ({_sql_list(_JOB_TYPES)})", name="ck_processing_jobs_job_type"
        ),
        sa.CheckConstraint("progress >= 0 AND progress <= 100", name="ck_processing_jobs_progress"),
        sa.CheckConstraint("attempt_count >= 0", name="ck_processing_jobs_attempt_count"),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("idempotency_key", name="uq_processing_jobs_idempotency_key"),
        comment="Background job status. This is not the document lifecycle status.",
    )
    op.create_index("ix_processing_jobs_status", "processing_jobs", ["status"])
    op.create_index("ix_processing_jobs_document_id", "processing_jobs", ["document_id"])
    op.create_index("ix_processing_jobs_correlation_id", "processing_jobs", ["correlation_id"])
    op.execute(
        """
        CREATE TRIGGER trg_processing_jobs_set_updated_at
        BEFORE UPDATE ON processing_jobs
        FOR EACH ROW
        EXECUTE FUNCTION caredocs_set_updated_at();
        """
    )

    op.create_table(
        "processing_attempts",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("error_detail", sa.Text(), nullable=True),
        sa.Column("worker_hostname", sa.String(length=255), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            f"status IN ({_sql_list(_JOB_STATUSES)})", name="ck_processing_attempts_status"
        ),
        sa.CheckConstraint("attempt_number >= 1", name="ck_processing_attempts_attempt_number"),
        sa.ForeignKeyConstraint(["job_id"], ["processing_jobs.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("job_id", "attempt_number", name="uq_processing_attempts_job_number"),
        comment="One execution attempt for a processing job.",
    )


def downgrade() -> None:
    op.drop_table("processing_attempts")
    op.execute("DROP TRIGGER IF EXISTS trg_processing_jobs_set_updated_at ON processing_jobs")
    op.drop_table("processing_jobs")
    op.execute("DROP TRIGGER IF EXISTS trg_documents_set_updated_at ON documents")
    op.drop_table("documents")
    op.execute("DROP FUNCTION IF EXISTS caredocs_set_updated_at()")
    op.execute("DROP EXTENSION IF EXISTS vector")


def _sql_list(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{value}'" for value in values)
