"""Group parsed segments into invoice candidates.

A page boundary is not an invoice boundary. Segments that continue the same
invoice number stay together. A new invoice number starts a new candidate.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.models.records import DocumentSegment

_NUMBER = re.compile(
    r"(?i)\b(?:invoice|inv)\.?\s*(?:number|no|#)\.?\s*[:#-]?\s*([A-Za-z0-9][A-Za-z0-9\-_/]*)"
)
_BARE_NUMBER = re.compile(r"(?i)\binvoice\s+([A-Za-z][A-Za-z0-9\-_/]*\d[A-Za-z0-9\-_/]*)")


_SUPPLIER = re.compile(
    r"(?i)\b(?:supplier|vendor)\s*[:#-]?\s*"
    r"(.+?)(?=\s+(?:invoice|currency|customer|bill\s+to|sub\s*total|tax|total|date)\b|$)"
)
_CONTINUED = re.compile(r"(?i)\bcontinued\b")
_CLOSED_TOTAL = re.compile(r"(?i)(?<!sub)\btotal\b")


@dataclass
class InvoiceSpan:
    invoice_number: str | None
    segments: list[DocumentSegment] = field(default_factory=list)
    ambiguous: bool = False
    supplier_name: str | None = None


def invoice_numbers(text: str) -> list[str]:
    """Return distinct invoice identifiers in first-seen order.

    The same identifier is returned once. Comparison ignores case, and the
    original characters, including leading zeros, are preserved.
    """
    found: list[str] = []
    seen: set[str] = set()
    for match in (*_NUMBER.finditer(text), *_BARE_NUMBER.finditer(text)):
        value = match.group(1).strip(" .")
        key = value.casefold()
        if not value or key in seen:
            continue
        seen.add(key)
        found.append(value)
    return found


def group_segments(segments: list[DocumentSegment]) -> list[InvoiceSpan]:
    spans: list[InvoiceSpan] = []
    current: InvoiceSpan | None = None
    loose: list[DocumentSegment] = []
    for segment in segments:
        numbers = invoice_numbers(segment.text or "")
        if len(numbers) > 1:
            if current is not None:
                spans.append(current)
                current = None
            spans.append(InvoiceSpan(invoice_number=None, segments=[segment], ambiguous=True))
            continue
        if len(numbers) == 1:
            number = numbers[0]
            supplier = _supplier_name(segment.text or "")
            if current is not None and _same_invoice(current, number, supplier, segment.text or ""):
                if loose:
                    current.segments.extend(loose)
                    loose = []
                current.segments.append(segment)
                current.supplier_name = current.supplier_name or supplier
                continue
            if current is not None:
                spans.append(current)
            current = InvoiceSpan(
                invoice_number=number, segments=[*loose, segment], supplier_name=supplier
            )
            loose = []
            continue
        supplier = _supplier_name(segment.text or "")
        if (
            current is not None
            and supplier
            and current.supplier_name
            and supplier.casefold() != current.supplier_name.casefold()
        ):
            spans.append(current)
            current = None
            loose.append(segment)
            continue
        if current is not None:
            current.segments.append(segment)
            current.supplier_name = current.supplier_name or supplier
        else:
            loose.append(segment)
    if current is not None:
        spans.append(current)
    if loose:
        spans.append(InvoiceSpan(invoice_number=None, segments=loose))
    return spans


def _same_invoice(current: InvoiceSpan, number: str, supplier: str | None, text: str) -> bool:
    if current.invoice_number is None or current.invoice_number.casefold() != number.casefold():
        return False
    if (
        supplier
        and current.supplier_name
        and supplier.casefold() != current.supplier_name.casefold()
    ):
        return False
    current_text = "\n".join(segment.text or "" for segment in current.segments)
    both_closed = _has_closing_total(current_text) and _has_closing_total(text)
    continued = _CONTINUED.search(text) or _CONTINUED.search(current_text)
    return not both_closed or continued is not None


def _supplier_name(text: str) -> str | None:
    match = _SUPPLIER.search(text)
    if match is None:
        return None
    value = match.group(1).strip(" .")
    return value or None


def _has_closing_total(text: str) -> bool:
    if re.search(r"(?i)totals on", text):
        return False
    return _CLOSED_TOTAL.search(text) is not None
