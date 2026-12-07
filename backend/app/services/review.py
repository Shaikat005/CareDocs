"""Manual corrections and review decisions.

A correction increments the invoice version. A stale version is rejected so two
reviewers cannot overwrite each other. Re-extraction does not delete corrections.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.domain.lifecycle import DocumentStatus
from app.extraction.contracts import InvoiceDraft, LineItemDraft
from app.extraction.normalization import parse_date, parse_money
from app.models.invoices import (
    Invoice,
    InvoiceCorrection,
    InvoiceFieldEvidence,
    InvoiceLineItem,
    ReviewDecision,
    ValidationFinding,
    ValidationRun,
)
from app.models.records import Document, User
from app.schemas.invoices import (
    CorrectionRequest,
    CorrectionResponse,
    EvidenceResponse,
    FindingResponse,
    InvoiceListResponse,
    InvoiceResponse,
    LineItemResponse,
    ReviewRequest,
)
from app.services.parsing import _move

_TEXT_FIELDS = {"invoice_number", "supplier_name", "customer_name", "currency"}
_MONEY_FIELDS = {"subtotal", "tax", "total"}


def list_invoices(session: Session, document: Document) -> InvoiceListResponse:
    invoices = list(
        session.scalars(
            select(Invoice)
            .where(Invoice.document_id == document.id, Invoice.superseded_at.is_(None))
            .order_by(Invoice.sequence)
        )
    )
    latest_run_id = session.scalar(
        select(ValidationRun.id)
        .where(ValidationRun.document_id == document.id)
        .order_by(ValidationRun.created_at.desc())
        .limit(1)
    )
    findings = []
    if latest_run_id is not None:
        findings = list(
            session.scalars(
                select(ValidationFinding)
                .where(ValidationFinding.validation_run_id == latest_run_id)
                .order_by(ValidationFinding.rule_id)
            )
        )
    return InvoiceListResponse(
        invoices=[_invoice(session, invoice) for invoice in invoices],
        findings=[
            FindingResponse(
                rule_id=item.rule_id,
                severity=item.severity,
                message=item.message,
                field_name=item.field_name,
                invoice_id=item.invoice_id,
            )
            for item in findings
        ],
    )


def correct_invoice(
    session: Session,
    document: Document,
    invoice_id: uuid.UUID,
    actor: User,
    payload: CorrectionRequest,
) -> Invoice:
    invoice = _current(session, document, invoice_id)
    _check_version(invoice, payload.version)
    previous = getattr(invoice, payload.field_name)
    new_value = _apply(invoice, payload.field_name, payload.value)
    invoice.version += 1
    invoice.review_state = "open"
    invoice.updated_at = datetime.now(UTC)
    session.add(
        InvoiceCorrection(
            invoice_id=invoice.id,
            actor_id=actor.id,
            field_name=payload.field_name,
            previous_value=None if previous is None else str(previous),
            new_value=None if new_value is None else str(new_value),
        )
    )
    if DocumentStatus(document.status) is DocumentStatus.VALIDATED:
        _move(document, DocumentStatus.NEEDS_REVIEW)
    _revalidate(session, document)
    return invoice


def review_invoice(
    session: Session,
    document: Document,
    invoice_id: uuid.UUID,
    actor: User,
    payload: ReviewRequest,
) -> Invoice:
    invoice = _current(session, document, invoice_id)
    _check_version(invoice, payload.version)
    invoice.review_state = "accepted" if payload.decision == "accept" else "rejected"
    invoice.version += 1
    invoice.updated_at = datetime.now(UTC)
    session.add(
        ReviewDecision(
            invoice_id=invoice.id,
            actor_id=actor.id,
            decision=payload.decision,
            note=payload.note,
        )
    )
    current = list(
        session.scalars(
            select(Invoice).where(
                Invoice.document_id == document.id,
                Invoice.superseded_at.is_(None),
                Invoice.document_type != "non_invoice",
            )
        )
    )
    if current and all(item.review_state == "accepted" for item in current):
        if (
            DocumentStatus(document.status) is DocumentStatus.NEEDS_REVIEW
            and not _critical_findings(session, document)
        ):
            _move(document, DocumentStatus.VALIDATED)
    elif DocumentStatus(document.status) is DocumentStatus.VALIDATED:
        _move(document, DocumentStatus.NEEDS_REVIEW)
    return invoice


def _invoice(session: Session, invoice: Invoice) -> InvoiceResponse:
    lines = session.scalars(
        select(InvoiceLineItem)
        .where(InvoiceLineItem.invoice_id == invoice.id)
        .order_by(InvoiceLineItem.sequence)
    )
    evidence = session.scalars(
        select(InvoiceFieldEvidence).where(InvoiceFieldEvidence.invoice_id == invoice.id)
    )
    corrections = session.scalars(
        select(InvoiceCorrection)
        .where(InvoiceCorrection.invoice_id == invoice.id)
        .order_by(InvoiceCorrection.created_at)
    )
    return InvoiceResponse(
        id=invoice.id,
        sequence=invoice.sequence,
        version=invoice.version,
        document_type=invoice.document_type,
        invoice_number=invoice.invoice_number,
        invoice_date=invoice.invoice_date,
        invoice_date_raw=invoice.invoice_date_raw,
        supplier_name=invoice.supplier_name,
        customer_name=invoice.customer_name,
        subtotal=invoice.subtotal,
        tax=invoice.tax,
        total=invoice.total,
        currency=invoice.currency,
        method=invoice.method,
        line_items_state=invoice.line_items_state,
        review_state=invoice.review_state,
        warnings=list(invoice.warnings or []),
        line_items=[
            LineItemResponse(
                sequence=line.sequence,
                description=line.description,
                item_identifier=line.item_identifier,
                quantity=line.quantity,
                unit_price=line.unit_price,
                discount=line.discount,
                tax=line.tax,
                line_amount=line.line_amount,
                source_sheet=line.source_sheet,
                source_row=line.source_row,
                source_cell=line.source_cell,
            )
            for line in lines
        ],
        corrections=[
            CorrectionResponse(
                field_name=item.field_name,
                previous_value=item.previous_value,
                new_value=item.new_value,
            )
            for item in corrections
        ],
        evidence=[
            EvidenceResponse(
                field_name=item.field_name,
                state=item.state,
                segment_key=item.segment_key,
                page_number=item.page_number,
                sheet_name=item.sheet_name,
                row_number=item.row_number,
                cell_address=item.cell_address,
                source_text=item.source_text,
            )
            for item in evidence
        ],
    )


def _revalidate(session: Session, document: Document) -> None:
    from app.services.invoice_pipeline import _duplicate
    from app.validation.engine import validate_invoice

    invoices = list(
        session.scalars(
            select(Invoice).where(
                Invoice.document_id == document.id,
                Invoice.superseded_at.is_(None),
            )
        )
    )
    run = ValidationRun(document_id=document.id)
    session.add(run)
    session.flush()
    for invoice in invoices:
        if invoice.document_type == "non_invoice":
            continue
        for item in validate_invoice(
            _draft_from_invoice(session, invoice),
            duplicate=_duplicate(session, document, invoice),
        ):
            session.add(
                ValidationFinding(
                    validation_run_id=run.id,
                    invoice_id=invoice.id,
                    rule_id=item.rule_id,
                    severity=item.severity,
                    message=item.message,
                    field_name=item.field_name,
                )
            )


def _draft_from_invoice(session: Session, invoice: Invoice) -> InvoiceDraft:
    lines = list(
        session.scalars(
            select(InvoiceLineItem)
            .where(InvoiceLineItem.invoice_id == invoice.id)
            .order_by(InvoiceLineItem.sequence)
        )
    )
    if invoice.line_items_state == "unavailable":
        line_items = None
    else:
        line_items = [
            LineItemDraft(
                description=line.description,
                item_identifier=line.item_identifier,
                quantity=line.quantity,
                unit_price=line.unit_price,
                discount=line.discount,
                tax=line.tax,
                line_amount=line.line_amount,
            )
            for line in lines
        ]
    return InvoiceDraft(
        document_type=invoice.document_type,
        invoice_number=invoice.invoice_number,
        invoice_date=invoice.invoice_date,
        supplier_name=invoice.supplier_name,
        customer_name=invoice.customer_name,
        subtotal=invoice.subtotal,
        tax=invoice.tax,
        total=invoice.total,
        currency=invoice.currency,
        line_items=line_items,
        method="deterministic",
    )


def _critical_findings(session: Session, document: Document) -> bool:
    latest_run_id = session.scalar(
        select(ValidationRun.id)
        .where(ValidationRun.document_id == document.id)
        .order_by(ValidationRun.created_at.desc())
        .limit(1)
    )
    if latest_run_id is None:
        return False
    finding = session.scalar(
        select(ValidationFinding.id)
        .where(
            ValidationFinding.validation_run_id == latest_run_id,
            ValidationFinding.severity == "error",
        )
        .limit(1)
    )
    return finding is not None


def _current(session: Session, document: Document, invoice_id: uuid.UUID) -> Invoice:
    invoice = session.get(Invoice, invoice_id)
    if invoice is None or invoice.document_id != document.id or invoice.superseded_at is not None:
        raise AppError("The invoice was not found.", code="not_found", status_code=404)
    return invoice


def _check_version(invoice: Invoice, version: int) -> None:
    if invoice.version != version:
        raise AppError(
            "This invoice was updated. Reload it and try again.",
            code="stale_version",
            status_code=409,
        )


def _apply(invoice: Invoice, field_name: str, value: str | None) -> object:
    cleaned = None if value is None or value.strip() == "" else value.strip()
    if field_name in _TEXT_FIELDS:
        if (
            field_name == "currency"
            and cleaned is not None
            and (len(cleaned) != 3 or not cleaned.isalpha())
        ):
            raise AppError(
                "Enter a three-letter currency code.",
                code="invalid_correction",
                status_code=422,
            )
        if cleaned is None:
            stored = None
        elif field_name == "currency":
            stored = cleaned.upper()
        else:
            stored = cleaned
        setattr(invoice, field_name, stored)
        return stored
    if field_name == "invoice_date":
        parsed, ambiguous = parse_date(cleaned)
        if cleaned is not None and (parsed is None or ambiguous):
            raise AppError(
                "Enter an unambiguous date as YYYY-MM-DD.",
                code="invalid_correction",
                status_code=422,
            )
        invoice.invoice_date = parsed
        invoice.invoice_date_raw = cleaned
        return parsed
    amount, _currency, ambiguous = parse_money(cleaned)
    if cleaned is not None and (amount is None or ambiguous):
        raise AppError(
            "Enter a number that can be read exactly.", code="invalid_correction", status_code=422
        )
    if field_name not in _MONEY_FIELDS:
        raise AppError(
            "That field cannot be corrected.", code="invalid_correction", status_code=422
        )
    setattr(invoice, field_name, amount)
    return amount
