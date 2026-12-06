"""Compare two owned documents without changing their invoices."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.db.session import get_db
from app.models.invoices import Invoice
from app.models.reconciliation import ReconciliationFinding, ReconciliationRun
from app.models.records import Document, User
from app.reconciliation.service import compare_documents
from app.services.auth import get_current_user, require_csrf
from app.services.documents import owned_document

router = APIRouter(prefix="/reconciliation", tags=["reconciliation"])


class ReconciliationRequest(BaseModel):
    source_document_id: uuid.UUID
    reference_document_id: uuid.UUID


class FindingResponse(BaseModel):
    match_status: str
    match_label: str
    outcome_label: str
    field_name: str | None
    source_value: str | None
    reference_value: str | None
    difference: str | None
    outcome: str
    severity: str
    source_invoice_number: str | None
    reference_invoice_number: str | None
    supplier_name: str | None
    source_filename: str | None
    reference_filename: str | None
    source_invoice_id: uuid.UUID | None
    reference_invoice_id: uuid.UUID | None


class ReconciliationResponse(BaseModel):
    id: uuid.UUID
    status: str
    source_document_id: uuid.UUID
    reference_document_id: uuid.UUID
    summary: dict[str, int]
    findings: list[FindingResponse]


_MATCH_LABELS = {
    "matched": "Matched",
    "unmatched_source": "Unmatched source",
    "unmatched_reference": "Unmatched reference",
    "ambiguous": "Ambiguous",
}
_OUTCOME_LABELS = {
    "not_comparable": "Not comparable",
    "missing_source": "Missing on source",
    "missing_reference": "Missing on reference",
    "numeric_mismatch": "Amount differs",
    "conflict": "Values differ",
    "matched": "Matched",
    "unmatched_source": "Unmatched source",
    "unmatched_reference": "Unmatched reference",
    "ambiguous": "Ambiguous",
    "no_invoices": "No invoices",
}


@router.post("", response_model=ReconciliationResponse)
def create_reconciliation(
    payload: ReconciliationRequest,
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
    session: Session = Depends(get_db),
) -> ReconciliationResponse:
    source = owned_document(session, user.id, payload.source_document_id)
    reference = owned_document(session, user.id, payload.reference_document_id)
    if source is None or reference is None:
        raise AppError("The document was not found.", code="not_found", status_code=404)
    if source.id == reference.id:
        raise AppError(
            "Choose two different documents.",
            code="invalid_reconciliation",
            status_code=422,
        )
    run = compare_documents(session, source, reference)
    session.commit()
    return _response(session, run)


@router.get("/{run_id}", response_model=ReconciliationResponse)
def get_reconciliation(
    run_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> ReconciliationResponse:
    run = session.get(ReconciliationRun, run_id)
    if run is None or run.owner_id != user.id:
        raise AppError("The comparison was not found.", code="not_found", status_code=404)
    return _response(session, run)


def _response(session: Session, run: ReconciliationRun) -> ReconciliationResponse:
    findings = list(
        session.scalars(
            select(ReconciliationFinding)
            .where(ReconciliationFinding.run_id == run.id)
            .order_by(ReconciliationFinding.outcome)
        )
    )
    invoice_ids = {
        invoice_id
        for item in findings
        for invoice_id in (item.source_invoice_id, item.reference_invoice_id)
        if invoice_id is not None
    }
    invoices = {
        invoice.id: invoice
        for invoice in session.scalars(select(Invoice).where(Invoice.id.in_(invoice_ids)))
    } if invoice_ids else {}
    source = session.get(Document, run.source_document_id)
    reference = session.get(Document, run.reference_document_id)
    summary: dict[str, int] = {}
    seen: set[tuple[str, uuid.UUID | None, uuid.UUID | None]] = set()
    payload: list[FindingResponse] = []
    for item in findings:
        key = (item.match_status, item.source_invoice_id, item.reference_invoice_id)
        if key not in seen:
            seen.add(key)
            summary[item.match_status] = summary.get(item.match_status, 0) + 1
        source_invoice = invoices.get(item.source_invoice_id) if item.source_invoice_id else None
        reference_invoice = (
            invoices.get(item.reference_invoice_id) if item.reference_invoice_id else None
        )
        supplier = None
        if source_invoice is not None and source_invoice.supplier_name:
            supplier = source_invoice.supplier_name
        elif reference_invoice is not None:
            supplier = reference_invoice.supplier_name
        payload.append(
            FindingResponse(
                match_status=item.match_status,
                match_label=_MATCH_LABELS.get(item.match_status, item.match_status),
                outcome_label=_OUTCOME_LABELS.get(item.outcome, item.outcome.replace("_", " ")),
                field_name=item.field_name,
                source_value=item.source_value,
                reference_value=item.reference_value,
                difference=item.difference,
                outcome=item.outcome,
                severity=item.severity,
                source_invoice_number=(
                    None if source_invoice is None else source_invoice.invoice_number
                ),
                reference_invoice_number=(
                    None if reference_invoice is None else reference_invoice.invoice_number
                ),
                supplier_name=supplier,
                source_filename=None if source is None else source.original_filename,
                reference_filename=None if reference is None else reference.original_filename,
                source_invoice_id=item.source_invoice_id,
                reference_invoice_id=item.reference_invoice_id,
            )
        )
    return ReconciliationResponse(
        id=run.id,
        status=run.status,
        source_document_id=run.source_document_id,
        reference_document_id=run.reference_document_id,
        summary=summary,
        findings=payload,
    )
