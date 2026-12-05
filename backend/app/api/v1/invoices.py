"""Invoice inspection, correction, and review."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.db.session import get_db
from app.models.invoices import Invoice
from app.models.records import Document, User
from app.schemas.invoices import (
    CorrectionRequest,
    InvoiceListResponse,
    ReviewRequest,
    ReviewResponse,
)
from app.services.auth import get_current_user, require_csrf
from app.services.documents import owned_document
from app.services.review import correct_invoice, list_invoices, review_invoice

router = APIRouter(prefix="/documents", tags=["invoices"])


@router.get("/{document_id}/invoices", response_model=InvoiceListResponse)
def get_invoices(
    document_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> InvoiceListResponse:
    document = _owned(session, user.id, document_id)
    return list_invoices(session, document)


@router.post("/{document_id}/invoices/{invoice_id}/corrections", response_model=ReviewResponse)
def post_correction(
    document_id: uuid.UUID,
    invoice_id: uuid.UUID,
    payload: CorrectionRequest,
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
    session: Session = Depends(get_db),
) -> ReviewResponse:
    document = _owned(session, user.id, document_id)
    invoice = correct_invoice(session, document, invoice_id, user, payload)
    session.commit()
    return _response(invoice, document.status)


@router.post("/{document_id}/invoices/{invoice_id}/review", response_model=ReviewResponse)
def post_review(
    document_id: uuid.UUID,
    invoice_id: uuid.UUID,
    payload: ReviewRequest,
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
    session: Session = Depends(get_db),
) -> ReviewResponse:
    document = _owned(session, user.id, document_id)
    invoice = review_invoice(session, document, invoice_id, user, payload)
    session.commit()
    return _response(invoice, document.status)


def _owned(session: Session, owner_id: uuid.UUID, document_id: uuid.UUID) -> Document:
    document = owned_document(session, owner_id, document_id)
    if document is None:
        raise AppError("The document was not found.", code="not_found", status_code=404)
    return document


def _response(invoice: Invoice, status: str) -> ReviewResponse:
    return ReviewResponse(
        invoice_id=invoice.id,
        version=invoice.version,
        review_state=invoice.review_state,
        document_status=status,
        updated_at=invoice.updated_at,
    )
