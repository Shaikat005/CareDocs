"""Check model or parser claims against the authorized segment text.

A matching string is evidence that the value occurs in the cited context. It
is not semantic proof that the field is correct.
"""

from __future__ import annotations

from decimal import Decimal

from app.extraction.contracts import EvidenceState, FieldEvidence, InvoiceDraft
from app.models.records import DocumentSegment


def verify_draft(draft: InvoiceDraft, segments: list[DocumentSegment]) -> InvoiceDraft:
    by_key = {segment.segment_key: segment for segment in segments}
    chosen = [by_key[key] for key in draft.segment_keys if key in by_key] or segments
    corpus = "\n".join((segment.text or "") for segment in chosen)
    fields = {
        "invoice_number": draft.invoice_number_raw or draft.invoice_number,
        "invoice_date": draft.invoice_date_raw or _text(draft.invoice_date),
        "supplier_name": draft.supplier_name,
        "customer_name": draft.customer_name,
        "subtotal": draft.subtotal_raw or _text(draft.subtotal),
        "tax": draft.tax_raw or _text(draft.tax),
        "total": draft.total_raw or _text(draft.total),
        "currency": draft.currency,
    }
    evidence: list[FieldEvidence] = []
    for name, raw in fields.items():
        if raw is None or str(raw).strip() == "":
            evidence.append(FieldEvidence(field_name=name, state="MISSING"))
            continue
        evidence.append(_match(name, str(raw), chosen, corpus))
    draft.evidence = evidence
    return draft


def _match(name: str, raw: str, segments: list[DocumentSegment], corpus: str) -> FieldEvidence:
    needle = raw.strip()
    hits = [segment for segment in segments if needle.lower() in (segment.text or "").lower()]
    if len(hits) == 1:
        return _located(name, "SUPPORTED", needle, hits[0])
    if len(hits) > 1:
        return _located(name, "AMBIGUOUS", needle, hits[0])
    if needle.lower() in corpus.lower():
        return FieldEvidence(field_name=name, state="SUPPORTED", source_text=needle[:240])
    folded = _digits(needle)
    if folded and folded in _digits(corpus) and len(folded) >= 3:
        return FieldEvidence(
            field_name=name,
            state="AMBIGUOUS",
            source_text=needle[:240],
        )
    return FieldEvidence(field_name=name, state="MISSING", source_text=needle[:240])


def _located(name: str, state: EvidenceState, raw: str, segment: DocumentSegment) -> FieldEvidence:
    return FieldEvidence(
        field_name=name,
        state=state,
        segment_key=segment.segment_key,
        page_number=segment.page_number,
        frame_number=segment.frame_number,
        sheet_name=segment.sheet_name,
        source_text=raw[:240],
    )


def _text(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return format(value, "f")
    return str(value)


def _digits(value: str) -> str:
    return "".join(character for character in value if character.isdigit())
