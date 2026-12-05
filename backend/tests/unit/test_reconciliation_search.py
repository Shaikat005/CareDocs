"""Reconciliation matching and OCR quality scoring."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from app.extraction.providers.configured_provider import _response_format
from app.processing.ocr import OcrResult, OcrWord, readable, text_quality
from app.reconciliation.comparison import InvoiceRecord, compare_invoices, match_records


def test_confident_fragments_score_below_readable_words() -> None:
    garbage = OcrResult(
        text="a O Q",
        words=[_word("a", 90), _word("O", 88), _word("Q", 86)],
        mean_confidence=88,
    )
    readable_text = OcrResult(
        text="FRAME ONE INV-1001",
        words=[_word("FRAME", 70), _word("ONE", 70), _word("INV-1001", 70)],
        mean_confidence=70,
    )
    assert text_quality(readable_text) > text_quality(garbage)
    assert readable(readable_text)
    assert not readable(garbage)


def test_same_invoice_number_with_different_suppliers_does_not_match() -> None:
    source = _invoice("s", "INV-1", "Northwind", Decimal("10"))
    reference = _invoice("r", "INV-1", "Contoso", Decimal("10"))
    matches = match_records([source], [reference])
    assert [item.status for item in matches] == ["unmatched_source", "unmatched_reference"]


def test_total_mismatch_is_reported_and_missing_tax_is_not_zero() -> None:
    source = _invoice("s", "INV-1", "Northwind", Decimal("10"), tax=None)
    reference = _invoice("r", "INV-1", "Northwind", Decimal("12"), tax=Decimal("2"))
    matches = match_records([source], [reference])
    assert matches[0].status == "matched"
    outcomes = {item.field_name: item.outcome for item in matches[0].differences}
    assert outcomes["total"] == "numeric_mismatch"
    assert outcomes["tax"] == "missing_source"


def test_two_missing_values_are_not_financial_agreement() -> None:
    source = _invoice("s", "INV-1", "Northwind", None)
    reference = _invoice("r", "INV-1", "Northwind", None)
    outcomes = {item.field_name: item.outcome for item in compare_invoices(source, reference)}
    assert outcomes["total"] == "not_comparable"


def test_structured_output_schema_rejects_unknown_properties() -> None:
    schema = _response_format()["json_schema"]["schema"]
    assert schema["additionalProperties"] is False
    assert "line_items" in schema["required"]
    assert "total" in schema["required"]


def _word(text: str, confidence: float) -> OcrWord:
    return OcrWord(text=text, confidence=confidence, x=0, y=0, width=10, height=10)


def _invoice(
    invoice_id: str,
    number: str,
    supplier: str,
    total: Decimal | None,
    tax: Decimal | None = None,
) -> InvoiceRecord:
    return InvoiceRecord(
        invoice_id=invoice_id,
        document_id="doc",
        invoice_number=number,
        supplier_name=supplier,
        customer_name=None,
        invoice_date=date(2026, 3, 15),
        currency="USD",
        subtotal=total,
        tax=tax,
        total=total,
        lines=(),
    )
