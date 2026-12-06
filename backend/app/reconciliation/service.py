"""Persist a comparison without changing either invoice."""

from __future__ import annotations

import uuid
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.invoices import Invoice, InvoiceLineItem
from app.models.reconciliation import ReconciliationFinding, ReconciliationRun
from app.models.records import Document
from app.reconciliation.comparison import (
    InvoiceRecord,
    LineRecord,
    RecordMatch,
    match_records,
)


def compare_documents(session: Session, source: Document, reference: Document) -> ReconciliationRun:
    run = ReconciliationRun(
        owner_id=source.owner_id,
        source_document_id=source.id,
        reference_document_id=reference.id,
        status="SUCCEEDED",
    )
    session.add(run)
    session.flush()
    matches = match_records(_records(session, source), _records(session, reference))
    if not matches:
        session.add(
            ReconciliationFinding(
                run_id=run.id,
                match_status="unmatched_source",
                outcome="no_invoices",
                severity="warning",
            )
        )
    for match in matches:
        _store(session, run.id, match)
    return run


def _store(session: Session, run_id: uuid.UUID, match: RecordMatch) -> None:
    if not match.differences:
        session.add(
            ReconciliationFinding(
                run_id=run_id,
                source_invoice_id=_uuid(match.source.invoice_id if match.source else None),
                reference_invoice_id=_uuid(match.reference.invoice_id if match.reference else None),
                match_status=match.status,
                field_name="invoice",
                source_value=_identity(match.source),
                reference_value=_identity(match.reference),
                outcome=match.status,
                severity="info" if match.status == "matched" else "warning",
            )
        )
        return
    for item in match.differences:
        session.add(
            ReconciliationFinding(
                run_id=run_id,
                source_invoice_id=_uuid(match.source.invoice_id if match.source else None),
                reference_invoice_id=_uuid(match.reference.invoice_id if match.reference else None),
                match_status=match.status,
                field_name=item.field_name,
                source_value=item.source_value,
                reference_value=item.reference_value,
                difference=item.difference,
                outcome=item.outcome,
                severity=item.severity,
            )
        )


def _records(session: Session, document: Document) -> list[InvoiceRecord]:
    invoices = session.scalars(
        select(Invoice).where(
            Invoice.document_id == document.id,
            Invoice.superseded_at.is_(None),
            Invoice.document_type.in_(("invoice", "receipt", "credit_note")),
        )
    )
    records: list[InvoiceRecord] = []
    for invoice in invoices:
        lines = session.scalars(
            select(InvoiceLineItem)
            .where(InvoiceLineItem.invoice_id == invoice.id)
            .order_by(InvoiceLineItem.sequence)
        )
        records.append(
            InvoiceRecord(
                invoice_id=str(invoice.id),
                document_id=str(document.id),
                invoice_number=invoice.invoice_number,
                supplier_name=invoice.supplier_name,
                customer_name=invoice.customer_name,
                invoice_date=invoice.invoice_date,
                currency=invoice.currency,
                subtotal=invoice.subtotal,
                tax=invoice.tax,
                total=invoice.total,
                lines=tuple(
                    LineRecord(
                        identifier=line.item_identifier,
                        description=line.description,
                        quantity=_decimal(line.quantity),
                        unit_price=_decimal(line.unit_price),
                        line_amount=_decimal(line.line_amount),
                    )
                    for line in lines
                ),
            )
        )
    return records


def _identity(record: InvoiceRecord | None) -> str | None:
    if record is None:
        return None
    number = record.invoice_number or "No invoice number"
    if record.supplier_name:
        return f"{number} · {record.supplier_name}"
    return number


def _decimal(value: Decimal | None) -> Decimal | None:
    return None if value is None else Decimal(value)


def _uuid(value: str | None) -> uuid.UUID | None:
    return None if value is None else uuid.UUID(value)
