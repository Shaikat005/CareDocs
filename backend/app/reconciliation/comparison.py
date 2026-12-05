"""Deterministic invoice comparison.

Financial values are Decimal. A missing value is not zero, and two missing
values are not treated as agreement. The reference document is not ground truth.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.validation.financial import close

TOLERANCE = Decimal("0.01")


@dataclass(frozen=True)
class LineRecord:
    identifier: str | None
    description: str | None
    quantity: Decimal | None
    unit_price: Decimal | None
    line_amount: Decimal | None


@dataclass(frozen=True)
class InvoiceRecord:
    invoice_id: str
    document_id: str
    invoice_number: str | None
    supplier_name: str | None
    customer_name: str | None
    invoice_date: date | None
    currency: str | None
    subtotal: Decimal | None
    tax: Decimal | None
    total: Decimal | None
    lines: tuple[LineRecord, ...]


@dataclass(frozen=True)
class FieldDifference:
    field_name: str
    source_value: str | None
    reference_value: str | None
    difference: str | None
    outcome: str
    severity: str


@dataclass(frozen=True)
class RecordMatch:
    source: InvoiceRecord | None
    reference: InvoiceRecord | None
    status: str
    method: str
    differences: tuple[FieldDifference, ...]


def identity(record: InvoiceRecord) -> tuple[str, str] | None:
    if not record.invoice_number or not record.supplier_name:
        return None
    return (record.supplier_name.casefold().strip(), record.invoice_number.strip())


def match_records(
    source: list[InvoiceRecord], reference: list[InvoiceRecord]
) -> list[RecordMatch]:
    used: set[str] = set()
    results: list[RecordMatch] = []
    for item in source:
        key = identity(item)
        candidates = [
            other
            for other in reference
            if other.invoice_id not in used and key is not None and identity(other) == key
        ]
        if len(candidates) == 1:
            used.add(candidates[0].invoice_id)
            results.append(
                RecordMatch(
                    item,
                    candidates[0],
                    "matched",
                    "supplier_and_invoice_number",
                    tuple(compare_invoices(item, candidates[0])),
                )
            )
        elif len(candidates) > 1:
            results.append(RecordMatch(item, None, "ambiguous", "supplier_and_invoice_number", ()))
        else:
            results.append(RecordMatch(item, None, "unmatched_source", "none", ()))
    for other in reference:
        if other.invoice_id not in used:
            results.append(RecordMatch(None, other, "unmatched_reference", "none", ()))
    return results


def compare_invoices(source: InvoiceRecord, reference: InvoiceRecord) -> list[FieldDifference]:
    findings: list[FieldDifference] = []
    pairs = (
        ("invoice_number", source.invoice_number, reference.invoice_number),
        ("supplier_name", source.supplier_name, reference.supplier_name),
        ("customer_name", source.customer_name, reference.customer_name),
        ("currency", source.currency, reference.currency),
        ("invoice_date", _date(source.invoice_date), _date(reference.invoice_date)),
        ("subtotal", _money(source.subtotal), _money(reference.subtotal)),
        ("tax", _money(source.tax), _money(reference.tax)),
        ("total", _money(source.total), _money(reference.total)),
    )
    for name, left, right in pairs:
        findings.append(_compare_field(name, left, right, name in {"subtotal", "tax", "total"}))
    findings.extend(_compare_lines(source.lines, reference.lines))
    return [item for item in findings if item.outcome != "equivalent"]


def _compare_field(
    name: str, left: str | None, right: str | None, numeric: bool
) -> FieldDifference:
    if left is None and right is None:
        return FieldDifference(name, None, None, None, "not_comparable", "warning")
    if left is None:
        return FieldDifference(name, None, right, None, "missing_source", "error")
    if right is None:
        return FieldDifference(name, left, None, None, "missing_reference", "error")
    if numeric:
        source_amount = Decimal(left)
        reference_amount = Decimal(right)
        if close(source_amount, reference_amount):
            return FieldDifference(name, left, right, "0", "equivalent", "info")
        return FieldDifference(
            name,
            left,
            right,
            format(source_amount - reference_amount, "f"),
            "numeric_mismatch",
            "error",
        )
    if left.casefold().strip() == right.casefold().strip():
        return FieldDifference(name, left, right, None, "equivalent", "info")
    return FieldDifference(name, left, right, None, "conflict", "error")


def _compare_lines(
    source: tuple[LineRecord, ...], reference: tuple[LineRecord, ...]
) -> list[FieldDifference]:
    findings: list[FieldDifference] = []
    used: set[int] = set()
    for line in source:
        matches = [
            index
            for index, other in enumerate(reference)
            if index not in used and _same_line(line, other)
        ]
        if len(matches) != 1:
            findings.append(
                FieldDifference(
                    "line_item",
                    line.description or line.identifier,
                    None,
                    None,
                    "ambiguous" if len(matches) > 1 else "unmatched_source",
                    "warning",
                )
            )
            continue
        used.add(matches[0])
        other = reference[matches[0]]
        source_amount = line.line_amount
        reference_amount = other.line_amount
        if (
            source_amount is not None
            and reference_amount is not None
            and not close(source_amount, reference_amount)
        ):
            findings.append(
                FieldDifference(
                    "line_amount",
                    format(source_amount, "f"),
                    format(reference_amount, "f"),
                    format(source_amount - reference_amount, "f"),
                    "numeric_mismatch",
                    "error",
                )
            )
    for index, other in enumerate(reference):
        if index not in used:
            findings.append(
                FieldDifference(
                    "line_item",
                    None,
                    other.description or other.identifier,
                    None,
                    "unmatched_reference",
                    "warning",
                )
            )
    return findings


def _same_line(left: LineRecord, right: LineRecord) -> bool:
    if left.identifier and right.identifier:
        return left.identifier.casefold() == right.identifier.casefold()
    if left.description and right.description:
        return left.description.casefold().strip() == right.description.casefold().strip()
    return False


def _money(value: Decimal | None) -> str | None:
    return None if value is None else format(value, "f")


def _date(value: date | None) -> str | None:
    return None if value is None else value.isoformat()
