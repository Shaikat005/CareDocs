"""Parse the 100-page fixture through the worker task without model extraction."""

from __future__ import annotations

import hashlib
import uuid
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.core.config import get_settings
from app.models.records import Document, DocumentSegment, ProcessingJob, User
from app.repositories.jobs import JobRepository
from app.services.auth import hash_password
from app.services.parsing import JobResult, run_document_job
from app.storage.local import LocalFileStorage

PACK = Path("/home/shaikat/Downloads/CareDocs_Neutral_Demo_Test_Pack/documents/DOC_018.pdf")


@pytest.mark.integration
def test_worker_task_persists_one_hundred_pages_without_extraction(db_session: object) -> None:
    if not PACK.is_file():
        pytest.skip("Demo pack is not available on this machine")
    session = db_session
    payload = PACK.read_bytes()
    storage = LocalFileStorage(get_settings().storage_root)
    with PACK.open("rb") as handle:
        stored = storage.save_original(
            handle, original_filename="DOC_018.pdf", max_bytes=20_000_000
        )
    user = User(
        email=f"bulk-{uuid.uuid4()}@example.com",
        password_hash=hash_password("correct-horse"),
    )
    document = Document(
        owner_id=None,
        original_filename="DOC_018.pdf",
        file_format="pdf",
        byte_size=len(payload),
        sha256=hashlib.sha256(payload).hexdigest(),
        storage_key=stored.storage_key,
        status="QUEUED",
    )
    session.add(user)
    session.flush()
    document.owner_id = user.id
    session.add(document)
    session.flush()
    job = JobRepository(session).create_document_job(
        document_id=document.id, correlation_id=uuid.uuid4()
    )
    session.commit()
    job_id = job.id
    document_id = document.id
    assert run_document_job(job_id) is JobResult.DONE

    session.expire_all()
    stored_document = session.get(Document, document_id)
    assert stored_document is not None
    session.refresh(stored_document)
    assert stored_document.status == "PARSED"
    assert stored_document.page_count == 100
    count = session.scalar(
        select(func.count())
        .select_from(DocumentSegment)
        .where(DocumentSegment.document_id == document_id)
    )
    assert count == 100
    page = session.scalar(
        select(DocumentSegment).where(
            DocumentSegment.document_id == document_id,
            DocumentSegment.page_number == 10,
        )
    )
    assert page is not None
    descriptions = [
        row[0]
        for table in page.tables
        for row in table["rows"][1:]
        if row and row[0]
    ]
    assert descriptions == ["Industrial cable", "Mounting kit", "Service fee"]
    jobs = session.scalars(
        select(ProcessingJob)
        .where(ProcessingJob.document_id == document_id)
        .order_by(ProcessingJob.created_at)
    ).all()
    assert [(item.job_type, item.status) for item in jobs] == [
        ("document_processing", "SUCCEEDED"),
        ("document_extraction", "QUEUED"),
    ]
