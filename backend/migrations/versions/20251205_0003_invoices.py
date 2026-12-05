"""Quarantine ownerless documents and add invoice records.

Revision ID: 0003_invoices
Revises: 0002_processing
Create Date: 2025-12-05

Ownerless documents are preserved and marked quarantined. They are not assigned
to a user and they are not deleted. Databases that already applied an earlier
draft of 0002, which deleted those rows, cannot recover them.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003_invoices"
down_revision: str | None = "0002_processing"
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
    "VALIDATED",
    "COMPLETED",
    "NEEDS_REVIEW",
    "FAILED",
)
_MONEY = sa.Numeric(19, 4)


def upgrade() -> None:
    op.add_column(
        "documents",
        sa.Column(
            "quarantined",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )
    op.alter_column("documents", "owner_id", nullable=True)
    op.alter_column("documents", "file_format", nullable=True)
    op.execute("UPDATE documents SET quarantined = true WHERE owner_id IS NULL")
    op.drop_constraint("ck_documents_status", "documents", type_="check")
    op.create_check_constraint(
        "ck_documents_status",
        "documents",
        f"status IN ({_sql_list(_DOCUMENT_STATUSES)})",
    )
    op.drop_constraint("ck_processing_jobs_job_type", "processing_jobs", type_="check")
    op.create_check_constraint(
        "ck_processing_jobs_job_type",
        "processing_jobs",
        "job_type IN ('diagnostic', 'document_processing', 'document_extraction')",
    )
    op.create_table(
        "extraction_runs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("input_fingerprint", sa.String(64), nullable=False),
        sa.Column("prompt_version", sa.String(32), nullable=False),
        sa.Column("provider", sa.String(64), nullable=False),
        sa.Column("model", sa.String(128), nullable=True),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("error_code", sa.String(64), nullable=True),
        sa.Column("error_detail", sa.Text(), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
        sa.CheckConstraint(
            "status IN ('SUCCEEDED', 'FAILED', 'SKIPPED')",
            name="ck_extraction_runs_status",
        ),
    )
    op.create_index("ix_extraction_runs_document_id", "extraction_runs", ["document_id", "created_at"])
    op.create_table(
        "invoices",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("extraction_run_id", sa.Uuid(), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("document_type", sa.String(32), nullable=False),
        sa.Column("invoice_number", sa.String(128), nullable=True),
        sa.Column("invoice_date", sa.Date(), nullable=True),
        sa.Column("invoice_date_raw", sa.String(64), nullable=True),
        sa.Column("supplier_name", sa.String(512), nullable=True),
        sa.Column("customer_name", sa.String(512), nullable=True),
        sa.Column("subtotal", _MONEY, nullable=True),
        sa.Column("tax", _MONEY, nullable=True),
        sa.Column("total", _MONEY, nullable=True),
        sa.Column("currency", sa.String(3), nullable=True),
        sa.Column("discount", _MONEY, nullable=True),
        sa.Column("shipping", _MONEY, nullable=True),
        sa.Column("fees", _MONEY, nullable=True),
        sa.Column("rounding", _MONEY, nullable=True),
        sa.Column("tax_rate", sa.Numeric(8, 4), nullable=True),
        sa.Column("pricing", sa.String(32), server_default=sa.text("'unknown'"), nullable=False),
        sa.Column("line_items_state", sa.String(16), nullable=False),
        sa.Column("review_state", sa.String(16), server_default=sa.text("'open'"), nullable=False),
        sa.Column("method", sa.String(32), nullable=False),
        sa.Column("warnings", postgresql.JSONB(), nullable=False),
        sa.Column("superseded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["extraction_run_id"], ["extraction_runs.id"], ondelete="CASCADE"),
        sa.CheckConstraint("sequence >= 1", name="ck_invoices_sequence"),
        sa.CheckConstraint("version >= 1", name="ck_invoices_version"),
        sa.CheckConstraint(
            "document_type IN ('invoice', 'receipt', 'credit_note', 'non_invoice', 'unknown')",
            name="ck_invoices_document_type",
        ),
        sa.CheckConstraint(
            "line_items_state IN ('present', 'empty', 'unavailable')",
            name="ck_invoices_line_items_state",
        ),
        sa.CheckConstraint(
            "review_state IN ('open', 'accepted', 'rejected')",
            name="ck_invoices_review_state",
        ),
    )
    op.create_index("ix_invoices_document_current", "invoices", ["document_id", "superseded_at"])
    op.create_index("ix_invoices_number", "invoices", ["invoice_number"])
    op.create_table(
        "invoice_line_items",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("invoice_id", sa.Uuid(), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("item_identifier", sa.String(128), nullable=True),
        sa.Column("quantity", _MONEY, nullable=True),
        sa.Column("unit_price", _MONEY, nullable=True),
        sa.Column("discount", _MONEY, nullable=True),
        sa.Column("tax", _MONEY, nullable=True),
        sa.Column("line_amount", _MONEY, nullable=True),
        sa.Column("source_sheet", sa.String(255), nullable=True),
        sa.Column("source_row", sa.Integer(), nullable=True),
        sa.Column("source_cell", sa.String(32), nullable=True),
        sa.ForeignKeyConstraint(["invoice_id"], ["invoices.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("invoice_id", "sequence", name="uq_invoice_line_items_sequence"),
    )
    op.create_table(
        "invoice_field_evidence",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("invoice_id", sa.Uuid(), nullable=False),
        sa.Column("field_name", sa.String(64), nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("segment_key", sa.String(255), nullable=True),
        sa.Column("page_number", sa.Integer(), nullable=True),
        sa.Column("frame_number", sa.Integer(), nullable=True),
        sa.Column("sheet_name", sa.String(255), nullable=True),
        sa.Column("row_number", sa.Integer(), nullable=True),
        sa.Column("cell_address", sa.String(32), nullable=True),
        sa.Column("source_text", sa.Text(), nullable=True),
        sa.Column("coordinate_space", sa.String(64), nullable=True),
        sa.ForeignKeyConstraint(["invoice_id"], ["invoices.id"], ondelete="CASCADE"),
        sa.CheckConstraint(
            "state IN ('SUPPORTED', 'MISSING', 'AMBIGUOUS', 'CONFLICTING', 'UNVERIFIED')",
            name="ck_invoice_field_evidence_state",
        ),
    )
    op.create_table(
        "validation_runs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
    )
    op.create_table(
        "validation_findings",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("validation_run_id", sa.Uuid(), nullable=False),
        sa.Column("invoice_id", sa.Uuid(), nullable=True),
        sa.Column("rule_id", sa.String(16), nullable=False),
        sa.Column("severity", sa.String(16), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("field_name", sa.String(64), nullable=True),
        sa.ForeignKeyConstraint(["validation_run_id"], ["validation_runs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["invoice_id"], ["invoices.id"], ondelete="CASCADE"),
        sa.CheckConstraint("severity IN ('error', 'warning')", name="ck_validation_findings_severity"),
    )
    op.create_table(
        "invoice_corrections",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("invoice_id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("field_name", sa.String(64), nullable=False),
        sa.Column("previous_value", sa.Text(), nullable=True),
        sa.Column("new_value", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["invoice_id"], ["invoices.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"]),
    )
    op.create_table(
        "review_decisions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("invoice_id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("decision", sa.String(16), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["invoice_id"], ["invoices.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"]),
        sa.CheckConstraint("decision IN ('accept', 'reject')", name="ck_review_decisions_decision"),
    )


def downgrade() -> None:
    op.drop_table("review_decisions")
    op.drop_table("invoice_corrections")
    op.drop_table("validation_findings")
    op.drop_table("validation_runs")
    op.drop_table("invoice_field_evidence")
    op.drop_table("invoice_line_items")
    op.drop_table("invoices")
    op.drop_index("ix_extraction_runs_document_id", table_name="extraction_runs")
    op.drop_table("extraction_runs")
    op.execute("UPDATE documents SET status = 'NEEDS_REVIEW' WHERE status = 'VALIDATED'")
    op.drop_constraint("ck_documents_status", "documents", type_="check")
    op.create_check_constraint(
        "ck_documents_status",
        "documents",
        "status IN ('UPLOADED', 'QUEUED', 'PROCESSING', 'PARSED', 'EXTRACTING', "
        "'VALIDATING', 'INDEXING', 'COMPLETED', 'NEEDS_REVIEW', 'FAILED')",
    )
    op.execute(
        """
        DELETE FROM dispatch_outbox
        WHERE job_id IN (
            SELECT id FROM processing_jobs WHERE job_type = 'document_extraction'
        )
        """
    )
    op.execute(
        """
        DELETE FROM processing_attempts
        WHERE job_id IN (
            SELECT id FROM processing_jobs WHERE job_type = 'document_extraction'
        )
        """
    )
    op.execute("DELETE FROM processing_jobs WHERE job_type = 'document_extraction'")
    op.drop_constraint("ck_processing_jobs_job_type", "processing_jobs", type_="check")
    op.create_check_constraint(
        "ck_processing_jobs_job_type",
        "processing_jobs",
        "job_type IN ('diagnostic', 'document_processing')",
    )
    op.drop_column("documents", "quarantined")
    op.alter_column("documents", "owner_id", nullable=True)
    op.alter_column("documents", "file_format", nullable=True)


def _sql_list(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{value}'" for value in values)
