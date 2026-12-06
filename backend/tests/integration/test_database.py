"""Migration and schema checks against PostgreSQL."""

from __future__ import annotations

import os
import subprocess
import sys
import uuid
from pathlib import Path

import psycopg
import pytest
from alembic.runtime.migration import MigrationContext
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_engine
from app.domain.lifecycle import DocumentStatus, JobStatus
from app.models.records import Document, ProcessingJob, User
from app.services.documents import owned_document


@pytest.mark.integration
def test_migrations_enable_pgvector_and_create_tables(migrated_database: None) -> None:
    with get_engine().connect() as connection:
        extension = connection.execute(
            text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
        ).scalar_one()
        tables = set(
            connection.execute(
                text(
                    "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"
                )
            ).scalars()
        )
        revision = MigrationContext.configure(connection).get_current_revision()
    assert extension
    assert {
        "documents",
        "processing_jobs",
        "processing_attempts",
        "users",
        "user_sessions",
        "document_segments",
        "dispatch_outbox",
        "extraction_runs",
        "invoices",
        "invoice_line_items",
        "validation_findings",
        "invoice_corrections",
        "review_decisions",
    } <= tables
    assert revision == "0005_deferral"
    assert {
        "reconciliation_runs",
        "reconciliation_findings",
        "document_chunks",
        "extraction_deferrals",
    } <= tables


@pytest.mark.integration
def test_document_metadata_and_job_history(db_session: Session) -> None:
    user = User(email=f"{uuid.uuid4()}@example.com", password_hash="hash")
    db_session.add(user)
    db_session.flush()
    document = Document(
        owner_id=user.id,
        original_filename="invoice.pdf",
        file_format="pdf",
        content_type="application/pdf",
        byte_size=128,
        sha256="a" * 64,
        storage_key=f"originals/{uuid.uuid4()}",
        status=DocumentStatus.UPLOADED.value,
    )
    db_session.add(document)
    db_session.flush()
    for offset in (1, 2):
        db_session.add(
            ProcessingJob(
                document_id=document.id,
                job_type="document_processing",
                status=JobStatus.QUEUED.value,
                idempotency_key=f"document:{document.id}:{offset}",
                correlation_id=uuid.uuid4(),
            )
        )
    db_session.commit()
    count = db_session.execute(
        text("SELECT count(*) FROM processing_jobs WHERE document_id = :document_id"),
        {"document_id": document.id},
    ).scalar_one()
    assert count == 2


@pytest.mark.integration
def test_invalid_document_status_is_rejected(db_session: Session) -> None:
    user = User(email=f"{uuid.uuid4()}@example.com", password_hash="hash")
    db_session.add(user)
    db_session.flush()
    with pytest.raises(IntegrityError):
        db_session.execute(
            text(
                """
                INSERT INTO documents (
                    id, owner_id, original_filename, file_format,
                    byte_size, sha256, storage_key, status
                ) VALUES (
                    :id, :owner_id, 'bad.pdf', 'pdf', 1, :sha256, :storage_key, 'NOT_A_STATUS'
                )
                """
            ),
            {
                "id": uuid.uuid4(),
                "owner_id": user.id,
                "sha256": "b" * 64,
                "storage_key": f"originals/{uuid.uuid4()}",
            },
        )
        db_session.commit()
    db_session.rollback()


@pytest.mark.integration
def test_quarantined_document_is_not_visible(db_session: Session) -> None:
    user = User(email=f"{uuid.uuid4()}@example.com", password_hash="hash")
    db_session.add(user)
    db_session.flush()
    document = Document(
        owner_id=None,
        quarantined=True,
        original_filename="legacy.pdf",
        file_format=None,
        byte_size=12,
        sha256="c" * 64,
        storage_key=f"originals/{uuid.uuid4()}",
        status=DocumentStatus.UPLOADED.value,
    )
    db_session.add(document)
    db_session.commit()
    assert owned_document(db_session, user.id, document.id) is None


@pytest.mark.integration
def test_upgrade_from_the_initial_schema_quarantines_ownerless_documents(
    migrated_database: None,
) -> None:
    settings = get_settings()
    name = "caredocs_legacy_probe"
    admin = psycopg.connect(
        host=settings.postgres_host,
        port=settings.postgres_port,
        user=settings.postgres_user,
        password=settings.postgres_password.get_secret_value(),
        dbname="postgres",
        autocommit=True,
        connect_timeout=5,
    )
    with admin.cursor() as cursor:
        cursor.execute(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
            "WHERE datname = %s AND pid <> pg_backend_pid()",
            (name,),
        )
        cursor.execute(f'DROP DATABASE IF EXISTS "{name}"')
        cursor.execute(f'CREATE DATABASE "{name}"')
    admin.close()
    env = os.environ.copy()
    env["POSTGRES_DB"] = name
    backend = Path(__file__).resolve().parents[2]
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "0001_initial"],
        cwd=backend,
        env=env,
        check=True,
    )
    document_id = uuid.uuid4()
    with psycopg.connect(
        host=settings.postgres_host,
        port=settings.postgres_port,
        user=settings.postgres_user,
        password=settings.postgres_password.get_secret_value(),
        dbname=name,
        connect_timeout=5,
    ) as probe:
        probe.execute(
            """
            INSERT INTO documents (
                id, original_filename, content_type, byte_size, sha256, storage_key, status
            ) VALUES (%s, 'legacy.pdf', 'application/pdf', 12, %s, %s, 'UPLOADED')
            """,
            (document_id, "d" * 64, f"originals/{document_id}"),
        )
        probe.commit()
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=backend,
        env=env,
        check=True,
    )
    with psycopg.connect(
        host=settings.postgres_host,
        port=settings.postgres_port,
        user=settings.postgres_user,
        password=settings.postgres_password.get_secret_value(),
        dbname=name,
        connect_timeout=5,
    ) as probe:
        row = probe.execute(
            """
            SELECT original_filename, owner_id, quarantined
            FROM documents WHERE id = %s
            """,
            (document_id,),
        ).fetchone()
    assert row == ("legacy.pdf", None, True)
    with psycopg.connect(
        host=settings.postgres_host,
        port=settings.postgres_port,
        user=settings.postgres_user,
        password=settings.postgres_password.get_secret_value(),
        dbname="postgres",
        autocommit=True,
        connect_timeout=5,
    ) as admin:
        admin.execute(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
            "WHERE datname = %s AND pid <> pg_backend_pid()",
            (name,),
        )
        admin.execute(f'DROP DATABASE IF EXISTS "{name}"')
