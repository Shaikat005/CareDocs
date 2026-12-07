"""Invoice normalization, validation, and deterministic extraction."""

from __future__ import annotations

import hashlib
import uuid
from decimal import Decimal
from pathlib import Path

from app.extraction.contracts import DETERMINISTIC_VERSION, InvoiceDraft, LineItemDraft
from app.extraction.evidence import verify_draft
from app.extraction.labels import extract_labeled
from app.extraction.normalization import parse_date, parse_money
from app.extraction.segmentation import group_segments
from app.models.records import DocumentSegment
from app.processing.csv_processor import iter_csv_segments
from app.processing.limits import ProcessingLimits
from app.services.invoice_pipeline import _fingerprint
from app.validation.engine import validate_invoice


def test_money_and_dates_stay_null_when_ambiguous() -> None:
    amount, currency, ambiguous = parse_money("(1,150.00) USD")
    assert amount == Decimal("-1150.00")
    assert currency == "USD"
    assert ambiguous is False
    assert parse_money("1,234")[2] is True
    assert parse_money("1.234,56")[0] == Decimal("1234.56")
    parsed, _date_ambiguous = parse_date("2026-03-15")
    assert parsed is not None and parsed.isoformat() == "2026-03-15"
    assert parse_date("01/02/2026")[1] is True
    assert parse_date("31/01/2026")[0] is not None


def test_labeled_invoice_keeps_leading_zeros_and_checks_the_total() -> None:
    segment = _segment(
        "Invoice Number: INV-001\n"
        "Invoice Date: 2026-03-15\n"
        "Supplier: Northwind Traders\n"
        "Customer: Contoso Ltd\n"
        "Subtotal: 100.00\n"
        "Tax: 15.00\n"
        "Total: 115.00\n"
        "Currency: USD\n"
    )
    draft = verify_draft(extract_labeled(group_segments([segment])[0]), [segment])
    assert draft.invoice_number == "INV-001"
    assert draft.line_items is None
    assert draft.tax == Decimal("15.00")
    rules = {item.rule_id for item in validate_invoice(draft, duplicate=False)}
    assert "VAL-001" not in rules
    assert "VAL-007" not in rules
    assert "VAL-011" not in rules


def test_missing_tax_is_not_zero_and_duplicate_is_separate_from_the_file_hash() -> None:
    draft = InvoiceDraft(
        document_type="invoice",
        invoice_number="INV-9",
        invoice_date=None,
        supplier_name="Northwind",
        total=Decimal("10.00"),
        line_items=None,
    )
    rules = [item.rule_id for item in validate_invoice(draft, duplicate=True)]
    assert "VAL-009" in rules
    assert rules.count("VAL-001") >= 1


def test_line_mismatch_and_unavailable_lines_are_distinct() -> None:
    mismatch = InvoiceDraft(
        document_type="invoice",
        invoice_number="INV-2",
        invoice_date=None,
        supplier_name="Northwind",
        subtotal=Decimal("40"),
        total=Decimal("40"),
        line_items=[
            LineItemDraft(
                quantity=Decimal("2"), unit_price=Decimal("10"), line_amount=Decimal("40")
            )
        ],
    )
    assert any(item.rule_id == "VAL-005" for item in validate_invoice(mismatch, duplicate=False))
    unavailable = InvoiceDraft(
        document_type="receipt",
        total=Decimal("10"),
        line_items=None,
    )
    assert not any(
        item.rule_id == "VAL-006" for item in validate_invoice(unavailable, duplicate=False)
    )


def test_two_thousand_csv_rows_plus_the_header_use_five_batches(tmp_path: Path) -> None:
    path = tmp_path / "rows.csv"
    lines = ["invoice,amount"] + [f"INV-{index:05d},1.00" for index in range(2000)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    limits = ProcessingLimits(
        max_pages=10,
        max_frames=10,
        max_sheets=10,
        max_rows=5000,
        max_image_pixels=1000,
        max_zip_bytes=1000,
        max_zip_ratio=10,
        csv_batch_rows=500,
        ocr_language="eng",
        ocr_dpi=72,
        ocr_timeout_seconds=5,
        ocr_page_segmentation_mode=6,
        min_native_chars=10,
    )
    segments = list(iter_csv_segments(path, limits))
    assert len(segments) == 5
    assert segments[-1].row_end == 2001


def test_pages_with_the_same_invoice_number_stay_together() -> None:
    first = _segment("Invoice Number: INV-7\nTotal: 10.00", key="page:1", sequence=1)
    second = _segment("Continued items for the same bill", key="page:2", sequence=2)
    third = _segment("Invoice Number: INV-8\nTotal: 12.00", key="page:3", sequence=3)
    spans = group_segments([first, second, third])
    assert [span.invoice_number for span in spans] == ["INV-7", "INV-8"]
    assert [segment.segment_key for segment in spans[0].segments] == ["page:1", "page:2"]


def test_reprocessing_does_not_reuse_an_older_extractor_run() -> None:
    rows = [
        [
            "invoice_number",
            "invoice_date",
            "supplier_name",
            "customer_name",
            "subtotal",
            "tax",
            "total",
            "currency",
        ],
        [
            "INV-2026-0101",
            "2026-11-20",
            "Blue Harbor Networks Ltd",
            "Cedar Grove Services Ltd",
            "700",
            "70",
            "770",
            "USD",
        ],
    ]
    segment = _segment("sheet text", key="sheet-1")
    segment.content_type = "sheet"
    segment.tables = [{"rows": rows}]
    historical = hashlib.sha256(f"{segment.segment_key}:{segment.text}".encode()).hexdigest()
    assert DETERMINISTIC_VERSION == "deterministic-2"
    assert _fingerprint([segment]) != historical


def _segment(text: str, key: str = "page:1", sequence: int = 1) -> DocumentSegment:
    return DocumentSegment(
        id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        segment_key=key,
        sequence=sequence,
        content_type="page",
        extraction_method="native_pdf",
        text=text,
        tables=[],
        source_references=[],
        warnings=[],
    )
