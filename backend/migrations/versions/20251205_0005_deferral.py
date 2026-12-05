"""Quota deferral status and resume records.

Revision ID: 0005_deferral
Revises: 0004_search
Create Date: 2025-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_deferral"
down_revision: str | None = "0004_search"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_STATUSES = (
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
    "DEFERRED_QUOTA",
    "FAILED",
)
_PREVIOUS = tuple(status for status in _STATUSES if status != "DEFERRED_QUOTA")


def upgrade() -> None:
    op.drop_constraint("ck_documents_status", "documents", type_="check")
    op.create_check_constraint(
        "ck_documents_status",
        "documents",
        "status IN (" + ", ".join(f"'{status}'" for status in _STATUSES) + ")",
    )
    op.create_table(
        "extraction_deferrals",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("provider", sa.String(64), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("next_eligible_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"]),
    )


def downgrade() -> None:
    op.drop_table("extraction_deferrals")
    op.execute(
        "UPDATE documents SET status = 'NEEDS_REVIEW' WHERE status = 'DEFERRED_QUOTA'"
    )
    op.drop_constraint("ck_documents_status", "documents", type_="check")
    op.create_check_constraint(
        "ck_documents_status",
        "documents",
        "status IN (" + ", ".join(f"'{status}'" for status in _PREVIOUS) + ")",
    )
