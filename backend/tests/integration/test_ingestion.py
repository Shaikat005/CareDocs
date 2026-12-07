"""Authenticated upload, owner isolation, and a real Celery parse."""

from __future__ import annotations

import time
import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.session import get_session_factory
from app.main import create_app
from app.models.invoices import Invoice
from app.models.records import DocumentSegment, ProcessingJob, User
from app.services.auth import hash_password
from app.services.invoice_pipeline import run_extraction_job
from app.services.parsing import run_document_job
from tests.fixtures.pdfgen import build_text_pdf


@pytest.fixture
def api_client(migrated_database: None) -> Iterator[TestClient]:
    application = create_app()
    with TestClient(application) as client:
        yield client


def _user(email: str, password: str = "correct-horse") -> None:
    session = get_session_factory()()
    try:
        session.add(User(email=email, password_hash=hash_password(password)))
        session.commit()
    finally:
        session.close()


def _login(client: TestClient, email: str, password: str = "correct-horse") -> str:
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    token = response.json()["csrf_token"]
    assert isinstance(token, str)
    return token


@pytest.mark.integration
def test_register_creates_a_session(api_client: TestClient) -> None:
    email = f"register-{uuid.uuid4()}@example.com"
    created = api_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse"},
    )
    assert created.status_code == 201
    assert created.json()["user"]["email"] == email
    me = api_client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["user"]["email"] == email
    duplicate = api_client.post(
        "/api/v1/auth/register",
        json={"email": email.upper(), "password": "correct-horse"},
    )
    assert duplicate.status_code == 409


@pytest.mark.integration
def test_documents_require_an_owner(api_client: TestClient) -> None:
    denied = api_client.get("/api/v1/documents")
    assert denied.status_code == 401
    email = f"{uuid.uuid4()}@example.com"
    _user(email)
    csrf = _login(api_client, email)
    listing = api_client.get("/api/v1/documents")
    assert listing.status_code == 200
    assert listing.json()["total"] == 0
    bad = api_client.post(
        "/api/v1/auth/logout",
        headers={"X-CSRF-Token": "nope"},
    )
    assert bad.status_code == 403
    logout = api_client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf})
    assert logout.status_code == 204


@pytest.mark.integration
def test_upload_parses_a_pdf_and_hides_it_from_other_users(
    api_client: TestClient, db_session: Session
) -> None:
    owner = f"{uuid.uuid4()}@example.com"
    other = f"{uuid.uuid4()}@example.com"
    _user(owner)
    _user(other)
    csrf = _login(api_client, owner)
    payload = build_text_pdf(["Invoice INV-42 Total 10.00"])
    uploaded = api_client.post(
        "/api/v1/documents/upload",
        headers={"X-CSRF-Token": csrf},
        files=[("files", ("invoice.pdf", payload, "application/pdf"))],
    )
    assert uploaded.status_code == 200
    result = uploaded.json()["results"][0]
    assert result["accepted"] is True
    document_id = uuid.UUID(result["document_id"])
    job = db_session.scalars(
        select(ProcessingJob).where(
            ProcessingJob.document_id == document_id,
            ProcessingJob.job_type == "document_processing",
        )
    ).one()
    outcome = run_document_job(job.id)
    assert outcome.value == "done"
    db_session.expire_all()
    detail = api_client.get(f"/api/v1/documents/{document_id}")
    assert detail.status_code == 200
    assert detail.json()["status"] in {
        "PARSED",
        "EXTRACTING",
        "VALIDATING",
        "NEEDS_REVIEW",
        "VALIDATED",
    }
    content = api_client.get(f"/api/v1/documents/{document_id}/content")
    assert "INV-42" in content.json()["items"][0]["text"]
    again = run_document_job(job.id)
    assert again.value == "done"
    count = db_session.scalar(
        select(func.count())
        .select_from(DocumentSegment)
        .where(DocumentSegment.document_id == document_id)
    )
    assert count == 1
    deadline = time.monotonic() + 20
    extractions = list(
        db_session.scalars(
            select(ProcessingJob).where(
                ProcessingJob.document_id == document_id,
                ProcessingJob.job_type == "document_extraction",
            )
        )
    )
    assert extractions
    while any(job.status == "RUNNING" for job in extractions) and time.monotonic() < deadline:
        time.sleep(0.2)
        db_session.expire_all()
        extractions = list(
            db_session.scalars(
                select(ProcessingJob).where(
                    ProcessingJob.document_id == document_id,
                    ProcessingJob.job_type == "document_extraction",
                )
            )
        )
    for extraction in extractions:
        if extraction.status != "SUCCEEDED":
            extracted = run_extraction_job(extraction.id)
            assert extracted.value == "done"
    repeated = run_extraction_job(extractions[0].id)
    assert repeated.value == "done"
    db_session.expire_all()
    invoices = api_client.get(f"/api/v1/documents/{document_id}/invoices")
    assert invoices.status_code == 200
    body = invoices.json()
    assert body["invoices"][0]["invoice_number"] == "INV-42"
    assert body["invoices"][0]["total"].startswith("10")
    invoice_count = db_session.scalar(
        select(func.count()).select_from(Invoice).where(Invoice.document_id == document_id)
    )
    assert invoice_count == 1
    reviewed = api_client.get(f"/api/v1/documents/{document_id}")
    assert reviewed.json()["status"] == "NEEDS_REVIEW"
    assert reviewed.json()["search_index_status"] == "ready"
    assert reviewed.json()["search_embeddings"] >= 1
    semantic = api_client.post(
        "/api/v1/search",
        headers={"X-CSRF-Token": csrf},
        json={"query": "invoice total", "mode": "semantic"},
    )
    assert semantic.status_code == 200
    assert any(item["document_id"] == str(document_id) for item in semantic.json()["hits"])
    hybrid = api_client.post(
        "/api/v1/search",
        headers={"X-CSRF-Token": csrf},
        json={"query": "INV-42", "mode": "hybrid"},
    )
    assert hybrid.status_code == 200
    assert any(item["document_id"] == str(document_id) for item in hybrid.json()["hits"])

    other_client = TestClient(create_app())
    _login(other_client, other)
    hidden = other_client.get(f"/api/v1/documents/{document_id}")
    assert hidden.status_code == 404


@pytest.mark.integration
def test_rejected_upload_does_not_create_a_document(api_client: TestClient) -> None:
    email = f"{uuid.uuid4()}@example.com"
    _user(email)
    csrf = _login(api_client, email)
    response = api_client.post(
        "/api/v1/documents/upload",
        headers={"X-CSRF-Token": csrf},
        files=[("files", ("notes.pdf", b"not-a-pdf", "application/pdf"))],
    )
    assert response.status_code == 200
    assert response.json()["results"][0]["code"] == "signature_mismatch"
    listing = api_client.get("/api/v1/documents")
    assert listing.json()["total"] == 0
