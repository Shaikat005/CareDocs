"""Users, parsed segments, and recoverable task dispatch.

Revision ID: 0002_processing
Revises: 0001_initial
Create Date: 2025-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_processing"
down_revision: str | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_DOCUMENT_STATUSES = (
    "UPLOADED",
    "QUEUED",
    "PROCESSING",
    "PARSED",
    "EXTRACTING",
    "VALIDATING",
    "INDEXING",
    "COMPLETED",
    "NEEDS_REVIEW",
    "FAILED",
)
_FILE_FORMATS = ("pdf", "jpeg", "png", "tiff", "xlsx", "xls", "csv")


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.UniqueConstraint("email", name="uq_users_email"),
    )
    op.create_table(
        "user_sessions",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("csrf_token", sa.String(length=128), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("token_hash", name="uq_user_sessions_token_hash"),
    )
    op.create_index("ix_user_sessions_user_id", "user_sessions", ["user_id"])

    op.add_column("documents", sa.Column("owner_id", sa.Uuid(), nullable=True))
    op.add_column("documents", sa.Column("file_format", sa.String(length=16), nullable=True))
    # Rows that predate accounts stay in place with a null owner. Migration
    # 0003 marks them quarantined. They are not assigned to a user and they are
    # not deleted. An earlier draft of this revision deleted those rows.
    # Databases that already applied that draft cannot recover the deleted rows.
    op.add_column("documents", sa.Column("sheet_count", sa.Integer(), nullable=True))
    op.add_column("documents", sa.Column("row_count", sa.Integer(), nullable=True))
    op.add_column(
        "documents",
        sa.Column("warning_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
    )
    op.add_column("documents", sa.Column("duplicate_of_id", sa.Uuid(), nullable=True))
    op.add_column("documents", sa.Column("processor_version", sa.String(length=32), nullable=True))
    op.add_column("documents", sa.Column("error_code", sa.String(length=64), nullable=True))
    op.add_column("documents", sa.Column("parsed_at", sa.DateTime(timezone=True), nullable=True))
    op.create_foreign_key("fk_documents_owner_id", "documents", "users", ["owner_id"], ["id"])
    op.create_foreign_key(
        "fk_documents_duplicate_of_id", "documents", "documents", ["duplicate_of_id"], ["id"]
    )
    op.create_index("ix_documents_owner_created_at", "documents", ["owner_id", "created_at"])
    op.create_index("ix_documents_owner_sha256", "documents", ["owner_id", "sha256"])
    op.drop_constraint("ck_documents_status", "documents", type_="check")
    op.create_check_constraint(
        "ck_documents_status",
        "documents",
        f"status IN ({_sql_list(_DOCUMENT_STATUSES)})",
    )
    op.create_check_constraint(
        "ck_documents_file_format",
        "documents",
        f"file_format IN ({_sql_list(_FILE_FORMATS)})",
    )
    op.create_check_constraint("ck_documents_warning_count", "documents", "warning_count >= 0")
    op.add_column("processing_jobs", sa.Column("error_code", sa.String(length=64), nullable=True))

    op.create_table(
        "document_segments",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("segment_key", sa.String(length=255), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("content_type", sa.String(length=32), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=True),
        sa.Column("frame_number", sa.Integer(), nullable=True),
        sa.Column("sheet_name", sa.String(length=255), nullable=True),
        sa.Column("row_start", sa.Integer(), nullable=True),
        sa.Column("row_end", sa.Integer(), nullable=True),
        sa.Column("extraction_method", sa.String(length=32), nullable=False),
        sa.Column("text", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("tables", postgresql.JSONB(), nullable=False),
        sa.Column("source_references", postgresql.JSONB(), nullable=False),
        sa.Column("ocr_mean_confidence", sa.Numeric(5, 2), nullable=True),
        sa.Column("warnings", postgresql.JSONB(), nullable=False),
        sa.Column("preprocessing", sa.String(length=255), nullable=True),
        sa.Column("failed", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("sequence >= 1", name="ck_document_segments_sequence"),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("document_id", "segment_key", name="uq_document_segments_key"),
        comment="One page, frame, sheet, or CSV batch. Retries upsert the same segment key.",
    )
    op.create_index(
        "ix_document_segments_document_sequence",
        "document_segments",
        ["document_id", "sequence"],
    )
    op.create_table(
        "dispatch_outbox",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("task_name", sa.String(length=255), nullable=False),
        sa.Column("queue_name", sa.String(length=64), nullable=False),
        sa.Column(
            "state", sa.String(length=16), server_default=sa.text("'PENDING'"), nullable=False
        ),
        sa.Column("attempt_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("state IN ('PENDING', 'PUBLISHED')", name="ck_dispatch_outbox_state"),
        sa.ForeignKeyConstraint(["job_id"], ["processing_jobs.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("job_id", name="uq_dispatch_outbox_job_id"),
        comment="Jobs waiting to be published to Redis after the database commit.",
    )


def downgrade() -> None:
    op.drop_table("dispatch_outbox")
    op.drop_index("ix_document_segments_document_sequence", table_name="document_segments")
    op.drop_table("document_segments")
    op.drop_column("processing_jobs", "error_code")
    op.drop_constraint("ck_documents_warning_count", "documents", type_="check")
    op.drop_constraint("ck_documents_file_format", "documents", type_="check")
    op.execute("UPDATE documents SET status = 'PROCESSING' WHERE status = 'PARSED'")
    op.drop_constraint("ck_documents_status", "documents", type_="check")
    op.create_check_constraint(
        "ck_documents_status",
        "documents",
        "status IN ('UPLOADED', 'QUEUED', 'PROCESSING', 'EXTRACTING', 'VALIDATING', "
        "'INDEXING', 'COMPLETED', 'NEEDS_REVIEW', 'FAILED')",
    )
    op.drop_index("ix_documents_owner_sha256", table_name="documents")
    op.drop_index("ix_documents_owner_created_at", table_name="documents")
    op.drop_constraint("fk_documents_duplicate_of_id", "documents", type_="foreignkey")
    op.drop_constraint("fk_documents_owner_id", "documents", type_="foreignkey")
    op.drop_column("documents", "parsed_at")
    op.drop_column("documents", "error_code")
    op.drop_column("documents", "processor_version")
    op.drop_column("documents", "duplicate_of_id")
    op.drop_column("documents", "warning_count")
    op.drop_column("documents", "row_count")
    op.drop_column("documents", "sheet_count")
    op.drop_column("documents", "file_format")
    op.drop_column("documents", "owner_id")
    op.drop_index("ix_user_sessions_user_id", table_name="user_sessions")
    op.drop_table("user_sessions")
    op.drop_table("users")


def _sql_list(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{value}'" for value in values)
