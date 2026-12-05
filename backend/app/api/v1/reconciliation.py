"""Compare two owned documents without changing their invoices."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.db.session import get_db
from app.models.reconciliation import ReconciliationFinding, ReconciliationRun
from app.models.records import User
from app.reconciliation.service import compare_documents
from app.services.auth import get_current_user, require_csrf
from app.services.documents import owned_document

router = APIRouter(prefix="/reconciliation", tags=["reconciliation"])


class ReconciliationRequest(BaseModel):
    source_document_id: uuid.UUID
    reference_document_id: uuid.UUID


class FindingResponse(BaseModel):
    match_status: str
    field_name: str | None
    source_value: str | None
    reference_value: str | None
    difference: str | None
    outcome: str
    severity: str
    source_invoice_id: uuid.UUID | None
    reference_invoice_id: uuid.UUID | None


class ReconciliationResponse(BaseModel):
    id: uuid.UUID
    status: str
    source_document_id: uuid.UUID
    reference_document_id: uuid.UUID
    findings: list[FindingResponse]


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
    findings = session.scalars(
        select(ReconciliationFinding)
        .where(ReconciliationFinding.run_id == run.id)
        .order_by(ReconciliationFinding.outcome)
    )
    return ReconciliationResponse(
        id=run.id,
        status=run.status,
        source_document_id=run.source_document_id,
        reference_document_id=run.reference_document_id,
        findings=[
            FindingResponse(
                match_status=item.match_status,
                field_name=item.field_name,
                source_value=item.source_value,
                reference_value=item.reference_value,
                difference=item.difference,
                outcome=item.outcome,
                severity=item.severity,
                source_invoice_id=item.source_invoice_id,
                reference_invoice_id=item.reference_invoice_id,
            )
            for item in findings
        ],
    )
