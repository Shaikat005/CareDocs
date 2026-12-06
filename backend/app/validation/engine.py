"""Deterministic invoice checks. Rule ids are stable."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.extraction.contracts import InvoiceDraft
from app.validation.financial import close, line_expected, stated_total

_REQUIRED: dict[str, tuple[str, ...]] = {
    "invoice": ("invoice_number", "invoice_date", "supplier_name", "total"),
    "receipt": ("total",),
    "credit_note": ("invoice_number", "total"),
    "unknown": ("total",),
    "non_invoice": (),
}


@dataclass(frozen=True)
class Finding:
    rule_id: str
    severity: str
    message: str
    field_name: str | None = None


def validate_invoice(draft: InvoiceDraft, *, duplicate: bool) -> list[Finding]:
    findings: list[Finding] = []
    if draft.document_type == "non_invoice":
        return findings
    findings.extend(_missing(draft))
    findings.extend(_numbers(draft))
    findings.extend(_date(draft))
    findings.extend(_currency(draft))
    findings.extend(_lines(draft))
    findings.extend(_subtotal(draft))
    findings.extend(_total(draft))
    findings.extend(_tax(draft))
    if duplicate:
        findings.append(
            Finding(
                "VAL-009",
                "warning",
                "Another invoice with the same number, supplier, and total already exists.",
                "invoice_number",
            )
        )
    findings.extend(_adjustments(draft))
    findings.extend(_evidence(draft))
    return findings


def _missing(draft: InvoiceDraft) -> list[Finding]:
    required = _REQUIRED.get(draft.document_type, _REQUIRED["unknown"])
    findings: list[Finding] = []
    for field_name in required:
        if getattr(draft, field_name) is None:
            findings.append(
                Finding(
                    "VAL-001",
                    "error",
                    f"The {field_name.replace('_', ' ')} was not extracted.",
                    field_name,
                )
            )
    return findings


def _numbers(draft: InvoiceDraft) -> list[Finding]:
    findings: list[Finding] = []
    pairs = (
        ("subtotal", draft.subtotal_raw, draft.subtotal),
        ("tax", draft.tax_raw, draft.tax),
        ("total", draft.total_raw, draft.total),
    )
    for name, raw, value in pairs:
        if raw and value is None:
            findings.append(
                Finding(
                    "VAL-002", "error", f"The {name} value could not be read as a number.", name
                )
            )
    if draft.line_items:
        for line in draft.line_items:
            if line.line_amount_raw and line.line_amount is None:
                findings.append(
                    Finding(
                        "VAL-002",
                        "error",
                        "A line amount could not be read as a number.",
                        "line_amount",
                    )
                )
    return findings


def _date(draft: InvoiceDraft) -> list[Finding]:
    if draft.invoice_date_raw and draft.invoice_date is None:
        return [
            Finding(
                "VAL-003",
                "error",
                "The invoice date is missing or ambiguous.",
                "invoice_date",
            )
        ]
    if isinstance(draft.invoice_date, date):
        return []
    return []


def _currency(draft: InvoiceDraft) -> list[Finding]:
    if draft.currency and (len(draft.currency) != 3 or not draft.currency.isalpha()):
        return [
            Finding("VAL-004", "error", "The currency code is not a three-letter code.", "currency")
        ]
    return []


def _lines(draft: InvoiceDraft) -> list[Finding]:
    if not draft.line_items:
        return []
    findings: list[Finding] = []
    for line in draft.line_items:
        expected, reliable = line_expected(line.quantity, line.unit_price, line.discount, line.tax)
        if expected is None or line.line_amount is None:
            if line.quantity and line.unit_price and line.line_amount and line.tax is not None:
                findings.append(
                    Finding(
                        "VAL-010",
                        "warning",
                        "Line tax is present, so the line total was not recalculated.",
                        "line_amount",
                    )
                )
            continue
        if not reliable:
            continue
        if not close(expected, line.line_amount):
            difference = line.line_amount - expected
            label = line.description or "A line item"
            findings.append(
                Finding(
                    "VAL-005",
                    "error",
                    (
                        f"{label}: quantity {line.quantity} times unit price {line.unit_price} "
                        f"is {expected}, but the line amount is {line.line_amount} "
                        f"(difference {difference})."
                    ),
                    "line_amount",
                )
            )
    return findings


def _subtotal(draft: InvoiceDraft) -> list[Finding]:
    if draft.line_items is None or draft.subtotal is None:
        return []
    if any(line.line_amount is None for line in draft.line_items):
        return [
            Finding(
                "VAL-010",
                "warning",
                "The subtotal cannot be checked because a line amount is missing.",
                "subtotal",
            )
        ]
    total = sum((line.line_amount or Decimal("0") for line in draft.line_items), Decimal("0"))
    if draft.pricing == "tax_inclusive":
        return [
            Finding(
                "VAL-010",
                "warning",
                "Tax-inclusive lines were not compared with the subtotal.",
                "subtotal",
            )
        ]
    if not close(total, draft.subtotal):
        return [
            Finding(
                "VAL-006",
                "error",
                "The line amounts do not add up to the subtotal.",
                "subtotal",
            )
        ]
    return []


def _total(draft: InvoiceDraft) -> list[Finding]:
    if draft.total is None or draft.subtotal is None:
        return []
    expected, reliable = stated_total(
        subtotal=draft.subtotal,
        tax=draft.tax,
        discount=draft.discount,
        shipping=draft.shipping,
        fees=draft.fees,
        rounding=draft.rounding,
        pricing=draft.pricing,
    )
    if not reliable or expected is None:
        return [
            Finding(
                "VAL-010",
                "warning",
                "The total could not be checked from the stated components.",
                "total",
            )
        ]
    if not close(expected, draft.total):
        difference = draft.total - expected
        return [
            Finding(
                "VAL-007",
                "error",
                (
                    f"The printed total {draft.total} does not match the stated components "
                    f"{expected} (difference {difference})."
                ),
                "total",
            )
        ]
    return []


def _tax(draft: InvoiceDraft) -> list[Finding]:
    if draft.tax_rate is None or draft.subtotal is None or draft.tax is None:
        return []
    if draft.pricing == "tax_inclusive":
        return [
            Finding(
                "VAL-010",
                "warning",
                "The tax rate was not applied because pricing is tax-inclusive.",
                "tax",
            )
        ]
    rate = draft.tax_rate
    if rate > 1:
        rate = rate / Decimal("100")
    expected = draft.subtotal * rate
    if not close(expected, draft.tax):
        return [
            Finding("VAL-008", "error", "The tax amount does not match the stated rate.", "tax")
        ]
    return []


def _adjustments(draft: InvoiceDraft) -> list[Finding]:
    present = [draft.discount, draft.shipping, draft.fees, draft.rounding]
    if any(value is not None for value in present) and draft.total is None:
        return [
            Finding(
                "VAL-010",
                "warning",
                "Adjustments are present and the total was not stated.",
                "total",
            )
        ]
    return []


def _evidence(draft: InvoiceDraft) -> list[Finding]:
    findings: list[Finding] = []
    material = {"invoice_number", "invoice_date", "supplier_name", "total", "currency"}
    for item in draft.evidence:
        if item.field_name not in material:
            continue
        if item.state in {"MISSING", "CONFLICTING", "UNVERIFIED"} and _has_value(
            draft, item.field_name
        ):
            findings.append(
                Finding(
                    "VAL-011",
                    "error",
                    f"The {item.field_name.replace('_', ' ')} is not supported by the source text.",
                    item.field_name,
                )
            )
        elif item.state == "AMBIGUOUS" and _has_value(draft, item.field_name):
            findings.append(
                Finding(
                    "VAL-011",
                    "warning",
                    f"The {
                        item.field_name.replace('_', ' ')
                    } matches more than one source location.",
                    item.field_name,
                )
            )
    return findings


def _has_value(draft: InvoiceDraft, field_name: str) -> bool:
    return getattr(draft, field_name) is not None
