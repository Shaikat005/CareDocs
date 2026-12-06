"""A controlled provider double must not create an active invoice."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import func, select

from app.extraction.contracts import InvoiceDraft
from app.models.invoices import ExtractionRun, Invoice, ValidationFinding, ValidationRun
from app.models.records import Document, DocumentSegment, User
from app.services.auth import hash_password
from app.services.invoice_pipeline import _extract


class _NullProvider:
    name = "test-double"
    model = "null-result"
    input_tokens = 0
    output_tokens = 0

    def available(self) -> bool:
        return True

    def extract(self, context: str) -> InvoiceDraft:
        del context
        return InvoiceDraft()


@pytest.mark.integration
def test_all_null_provider_result_is_not_stored_as_an_invoice(
    db_session: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    session = db_session
    user = User(
        email=f"null-{uuid.uuid4()}@example.com",
        password_hash=hash_password("correct-horse"),
    )
    document = Document(
        owner_id=None,
        original_filename="narrative.pdf",
        file_format="pdf",
        byte_size=32,
        sha256="a" * 64,
        storage_key=f"originals/{uuid.uuid4()}",
        status="EXTRACTING",
    )
    session.add(user)
    session.flush()
    document.owner_id = user.id
    session.add(document)
    session.flush()
    session.add(
        DocumentSegment(
            document_id=document.id,
            segment_key="page:1",
            sequence=1,
            content_type="page",
            extraction_method="native_pdf",
            text="Invoice number: INV-NULL-1\nSupplier: Northwind\n",
            tables=[],
            source_references=[],
            warnings=[],
        )
    )
    session.commit()
    monkeypatch.setattr(
        "app.services.invoice_pipeline.ConfiguredProvider",
        lambda _settings: _NullProvider(),
    )
    _extract(session, document)
    session.commit()
    invoices = session.scalars(
        select(Invoice).where(Invoice.document_id == document.id)
    ).all()
    runs = session.scalars(
        select(ExtractionRun).where(ExtractionRun.document_id == document.id)
    ).all()
    findings = session.scalars(
        select(ValidationFinding)
        .join(ValidationRun, ValidationRun.id == ValidationFinding.validation_run_id)
        .where(ValidationRun.document_id == document.id)
    ).all()
    assert invoices == []
    assert runs
    assert runs[0].status == "SUCCEEDED"
    assert any(item.rule_id == "VAL-010" for item in findings)
    stored = session.scalar(
        select(func.count()).select_from(Invoice).where(Invoice.document_id == document.id)
    )
    assert stored == 0
