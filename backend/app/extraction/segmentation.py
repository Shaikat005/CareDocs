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


@dataclass
class InvoiceSpan:
    invoice_number: str | None
    segments: list[DocumentSegment] = field(default_factory=list)
    ambiguous: bool = False


def invoice_numbers(text: str) -> list[str]:
    """Return distinct invoice identifiers in first-seen order.

    The same identifier is returned once. Comparison ignores case, and the
    original characters, including leading zeros, are preserved.
    """
    found: list[str] = []
    seen: set[str] = set()
    for match in _NUMBER.finditer(text):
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
            if current is not None and _same_invoice(current.invoice_number, number):
                if loose:
                    current.segments.extend(loose)
                    loose = []
                current.segments.append(segment)
                continue
            if current is not None:
                spans.append(current)
            current = InvoiceSpan(invoice_number=number, segments=[*loose, segment])
            loose = []
            continue
        if current is not None:
            current.segments.append(segment)
        else:
            loose.append(segment)
    if current is not None:
        spans.append(current)
    if loose:
        spans.append(InvoiceSpan(invoice_number=None, segments=loose))
    return spans


def _same_invoice(current: str | None, number: str) -> bool:
    return current is not None and current.casefold() == number.casefold()
