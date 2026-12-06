"""Label extraction for text that already names its fields.

Only a value that follows a recognized label is kept. Missing labels stay null.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from app.extraction.contracts import DocumentKind, InvoiceDraft
from app.extraction.normalization import parse_date, parse_money
from app.extraction.segmentation import InvoiceSpan
from app.extraction.tabular import lines_for_span

_LABELS: tuple[tuple[str, str], ...] = (
    (
        "invoice_number",
        r"(?i)\b(?:invoice|inv)\.?\s*(?:no|number|#)\.?\s*[:#-]?\s*(\S+)",
    ),
    ("invoice_date", r"(?i)\b(?:invoice date|date)\s*[:#-]?\s*([0-9][0-9./-]{6,})"),
    (
        "supplier_name",
        r"(?i)\b(?:supplier|vendor)\s*[:#-]?\s*"
        r"(.+?)(?=\s+(?:invoice|currency|customer|bill\s+to|sub\s*total|tax|total|date)\b|$)",
    ),
    (
        "customer_name",
        r"(?i)\b(?:customer|bill to|client)\s*[:#-]?\s*"
        r"(.+?)(?=\s+(?:invoice|currency|supplier|vendor|sub\s*total|tax|total|date)\b|$)",
    ),
    ("subtotal", r"(?i)\bsub\s*total\b\s*[:#-]?\s*([^\n]+)"),
    ("tax", r"(?i)\b(?:tax|vat|gst)\s*[:#-]?\s*([^\n]+)"),
    ("total", r"(?i)\b(?:amount due|grand total|total)\b\s*[:#-]?\s*([^\n]+)"),
    ("currency", r"(?i)\bcurrency\s*[:#-]?\s*([A-Za-z]{3})"),
)


def extract_labeled(span: InvoiceSpan) -> InvoiceDraft:
    text = "\n".join(segment.text or "" for segment in span.segments)
    values = {name: _first(pattern, text) for name, pattern in _LABELS}
    date_raw = values["invoice_date"]
    parsed_date, ambiguous_date = parse_date(date_raw)
    money: dict[str, tuple[object, str | None, bool]] = {}
    for name in ("subtotal", "tax", "total"):
        money[name] = parse_money(values[name])
    warnings: list[str] = []
    if span.ambiguous:
        warnings.append("This region contains more than one invoice number.")
    if ambiguous_date:
        warnings.append("The invoice date is ambiguous and was not normalized.")
        parsed_date = None
    if any(item[2] for item in money.values()):
        warnings.append("A monetary value is ambiguous and was not normalized.")
    parsed_lines, line_warnings = lines_for_span(span.segments)
    warnings.extend(line_warnings)
    line_items = parsed_lines or None
    financial = _financial_document(text, values, span, line_items)
    document_type: DocumentKind = "invoice"
    if re.search(r"(?i)\bcredit note\b", text):
        document_type = "credit_note"
    elif re.search(r"(?i)\breceipt\b", text) and values["invoice_number"] is None:
        document_type = "receipt"
    elif not financial:
        document_type = "non_invoice"
    if (
        financial
        and values["invoice_number"] is None
        and values["total"] is None
        and not span.invoice_number
    ):
        warnings.append(
            "This looks like a financial document, but the invoice number and total were not found."
        )
    total, total_currency, total_ambiguous = money["total"]
    subtotal, _, subtotal_ambiguous = money["subtotal"]
    tax, _, tax_ambiguous = money["tax"]
    return InvoiceDraft(
        document_type=document_type,
        invoice_number=values["invoice_number"] or span.invoice_number,
        invoice_number_raw=values["invoice_number"] or span.invoice_number,
        invoice_date=parsed_date,
        invoice_date_raw=date_raw,
        supplier_name=values["supplier_name"],
        customer_name=values["customer_name"],
        subtotal=None if subtotal_ambiguous else subtotal,
        tax=None if tax_ambiguous else tax,
        total=None if total_ambiguous else total,
        currency=(values["currency"] or total_currency or "").upper() or None,
        subtotal_raw=values["subtotal"],
        tax_raw=values["tax"],
        total_raw=values["total"],
        line_items=line_items,
        warnings=warnings,
        method="deterministic",
        segment_keys=[segment.segment_key for segment in span.segments],
    )


_FINANCIAL = re.compile(
    r"(?i)\b(?:invoice|receipt|credit note|subtotal|amount due|unit price|qty|quantity)\b"
)
_NARRATIVE = re.compile(r"(?i)\b(?:please pay|billed|amount to settle|to settle|supplied by)\b")
_MONEY = re.compile(r"\b\d+\.\d{2}\b")
_NARRATIVE_AMOUNT = re.compile(
    r"(?i)\b\d+(?:\.\d{2})?\s*(?:usd|eur|gbp|pounds?|dollars?|euros?)\b"
)


def _financial_document(
    text: str,
    values: dict[str, str | None],
    span: InvoiceSpan,
    line_items: Sequence[object] | None,
) -> bool:
    """A missing number or total does not by itself make a document unrelated."""
    if span.invoice_number or line_items:
        return True
    labeled = ("invoice_number", "subtotal", "tax", "total")
    if any(values[name] for name in labeled):
        return True
    if values["supplier_name"] and _MONEY.search(text):
        return True
    if _NARRATIVE.search(text) and (_MONEY.search(text) or _NARRATIVE_AMOUNT.search(text)):
        return True
    return _FINANCIAL.search(text) is not None


def _first(pattern: str, text: str) -> str | None:
    match = re.search(pattern, text)
    if match is None:
        return None
    value = match.group(1).strip()
    return value or None
