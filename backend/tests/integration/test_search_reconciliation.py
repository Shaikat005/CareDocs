"""Keyword search, owner isolation, and PDF-style invoice comparison."""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.session import get_session_factory
from app.extraction.exceptions import ProviderFailure
from app.extraction.quota import reserve_quota
from app.main import create_app
from app.models.invoices import ExtractionRun, Invoice
from app.models.records import Document, DocumentSegment, User
from app.services.auth import hash_password
from tests.integration.test_ingestion import _login


@pytest.fixture
def api_client(migrated_database: None) -> Iterator[TestClient]:
    application = create_app()
    with TestClient(application) as client:
        yield client


@pytest.mark.integration
def test_keyword_search_reconciliation_and_quota(
    api_client: TestClient, db_session: Session, redis_client: object
) -> None:
    owner = _account("search-owner@example.com")
    other = _account("search-other@example.com")
    source = _document(db_session, owner, "source.pdf", "Networking equipment invoice INV-9")
    reference = _document(db_session, owner, "reference.xlsx", "Reference workbook")
    hidden = _document(db_session, other, "hidden.pdf", "Secret invoice INV-9")
    _invoice(db_session, source, "INV-9", "Northwind", Decimal("10.00"))
    _invoice(db_session, reference, "INV-9", "Northwind", Decimal("12.00"))
    _invoice(db_session, hidden, "INV-9", "Northwind", Decimal("10.00"))
    db_session.commit()

    token = _login(api_client, "search-owner@example.com")
    found = api_client.post(
        "/api/v1/search",
        headers={"X-CSRF-Token": token},
        json={"query": "INV-9", "mode": "keyword"},
    )
    assert found.status_code == 200
    filenames = {item["filename"] for item in found.json()["hits"]}
    assert "source.pdf" in filenames
    assert "hidden.pdf" not in filenames

    compared = api_client.post(
        "/api/v1/reconciliation",
        headers={"X-CSRF-Token": token},
        json={"source_document_id": str(source.id), "reference_document_id": str(reference.id)},
    )
    assert compared.status_code == 200
    totals = [item for item in compared.json()["findings"] if item["field_name"] == "total"]
    assert totals[0]["outcome"] == "numeric_mismatch"

    other_token = _login(api_client, "search-other@example.com")
    denied = api_client.post(
        "/api/v1/reconciliation",
        headers={"X-CSRF-Token": other_token},
        json={"source_document_id": str(source.id), "reference_document_id": str(reference.id)},
    )
    assert denied.status_code == 404

    token = _login(api_client, "search-owner@example.com")
    indexed = api_client.post(
        f"/api/v1/documents/{source.id}/index",
        headers={"X-CSRF-Token": token},
    )
    assert indexed.status_code == 200
    assert indexed.json()["embeddings"] >= 1

    semantic = api_client.post(
        "/api/v1/search",
        headers={"X-CSRF-Token": token},
        json={"query": "computer networking equipment", "mode": "semantic"},
    )
    assert semantic.status_code == 200
    assert any(item["filename"] == "source.pdf" for item in semantic.json()["hits"])

    hybrid = api_client.post(
        "/api/v1/search",
        headers={"X-CSRF-Token": token},
        json={"query": "INV-9", "mode": "hybrid"},
    )
    assert hybrid.status_code == 200
    assert hybrid.json()["mode"] == "hybrid"
    assert any(item["filename"] == "source.pdf" for item in hybrid.json()["hits"])

    other_token = _login(api_client, "search-other@example.com")
    hidden_semantic = api_client.post(
        "/api/v1/search",
        headers={"X-CSRF-Token": other_token},
        json={"query": "computer networking equipment", "mode": "semantic"},
    )
    assert hidden_semantic.status_code == 200
    assert all(item["filename"] != "source.pdf" for item in hidden_semantic.json()["hits"])

    capabilities = api_client.get("/api/v1/system/capabilities")
    assert capabilities.status_code == 200
    assert "api_key" not in capabilities.text
    assert capabilities.json()["paid_fallback"] is False

    for key in redis_client.scan_iter("caredocs:llm:*"):  # type: ignore[attr-defined]
        redis_client.delete(key)  # type: ignore[attr-defined]
    limited = Settings(redis_url=os.environ["REDIS_URL"], llm_max_requests_per_minute=1)
    reserve_quota(limited, estimated_tokens=10)
    with pytest.raises(ProviderFailure):
        reserve_quota(limited, estimated_tokens=10)


def _account(email: str) -> User:
    session = get_session_factory()()
    try:
        user = User(email=email, password_hash=hash_password("correct-horse"))
        session.add(user)
        session.commit()
        session.refresh(user)
        return user
    finally:
        session.close()


def _document(session: Session, owner: User, filename: str, text: str) -> Document:
    document = Document(
        owner_id=owner.id,
        original_filename=filename,
        file_format="pdf" if filename.endswith(".pdf") else "xlsx",
        byte_size=32,
        sha256=uuid.uuid4().hex + uuid.uuid4().hex,
        storage_key=f"tests/{uuid.uuid4()}",
        status="PARSED",
    )
    session.add(document)
    session.flush()
    session.add(
        DocumentSegment(
            document_id=document.id,
            segment_key="page:1",
            sequence=1,
            content_type="page",
            extraction_method="native_pdf",
            text=text,
        )
    )
    return document


def _invoice(
    session: Session, document: Document, number: str, supplier: str, total: Decimal
) -> None:
    run = ExtractionRun(
        document_id=document.id,
        input_fingerprint="a" * 64,
        prompt_version="deterministic-1",
        provider="deterministic",
        status="SUCCEEDED",
        payload=[],
    )
    session.add(run)
    session.flush()
    session.add(
        Invoice(
            document_id=document.id,
            extraction_run_id=run.id,
            sequence=1,
            document_type="invoice",
            invoice_number=number,
            supplier_name=supplier,
            total=total,
            currency="USD",
            line_items_state="empty",
            method="deterministic",
            warnings=[],
        )
    )
