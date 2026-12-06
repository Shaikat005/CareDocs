"""Regression checks for the manual QA findings.

Expected values live in this harness. They are not passed to an extraction model.
"""

from __future__ import annotations

import uuid
from collections import Counter
from decimal import Decimal
from pathlib import Path

import pytest

from app.extraction.contracts import InvoiceDraft, LineItemDraft
from app.extraction.evidence import verify_draft
from app.extraction.labels import extract_labeled
from app.extraction.normalization import parse_money
from app.extraction.segmentation import group_segments, invoice_numbers
from app.extraction.tabular import extract_tables, lines_from_tables
from app.models.records import DocumentSegment
from app.processing.contracts import ContentSegment
from app.processing.csv_processor import iter_csv_segments
from app.processing.limits import ProcessingLimits
from app.processing.pdf import _choose_tables, iter_pdf_segments
from app.processing.spreadsheet import iter_xls_segments, iter_xlsx_segments
from app.reconciliation.comparison import InvoiceRecord, LineRecord, match_records
from app.services.invoice_pipeline import _drafts, _maybe_model, _persistable
from app.validation.engine import validate_invoice
from tests.fixtures.pdfgen import build_text_pdf

PACK = Path("/home/shaikat/Downloads/CareDocs_Neutral_Demo_Test_Pack")


def limits() -> ProcessingLimits:
    return ProcessingLimits(
        max_pages=1000,
        max_frames=20,
        max_sheets=10,
        max_rows=5000,
        max_image_pixels=5_000_000,
        max_zip_bytes=20_000_000,
        max_zip_ratio=50,
        csv_batch_rows=500,
        ocr_language="eng",
        ocr_dpi=72,
        ocr_timeout_seconds=5,
        ocr_page_segmentation_mode=6,
        min_native_chars=40,
    )


def test_repeated_invoice_identifiers_are_one_invoice() -> None:
    text = "\n".join(
        [
            "INVOICE",
            "BILL TO INVOICE DETAILS",
            "Invoice number: INV-2026-0104",
            "Invoice date: 2026-11-20",
            "Invoice number: INV-2026-0104",
        ]
    )
    assert invoice_numbers(text) == ["INV-2026-0104"]
    spans = group_segments([_model("page:1", text), _model("page:2", text)])
    assert len(spans) == 1
    assert spans[0].ambiguous is False


def test_leading_zeros_in_an_invoice_number_are_preserved() -> None:
    assert invoice_numbers("Invoice no. 00123") == ["00123"]


def test_parenthetical_currency_does_not_negate_the_amount() -> None:
    amount, currency, ambiguous = parse_money("(USD) 300.00")
    assert amount == Decimal("300.00")
    assert currency == "USD"
    assert ambiguous is False
    negative, _, _ = parse_money("(300.00)")
    assert negative == Decimal("-300.00")


def test_underscore_and_camel_case_headers_map_to_invoice_fields() -> None:
    segment = _model(
        "sheet:1",
        "",
        content_type="sheet",
        tables=[
            {
                "rows": [
                    [
                        "invoice_number",
                        "invoiceDate",
                        "supplier_name",
                        "customer_name",
                        "subtotal",
                        "tax",
                        "total",
                        "currency",
                    ],
                    ["INV-100", "2026-11-20", "Northwind", "Contoso", "10", "1", "11", "USD"],
                    ["INV-200", "2026-11-21", "Fabrikam", "Contoso", "4", "", "4", "USD"],
                ]
            }
        ],
    )
    drafts, warnings = extract_tables([segment])
    assert warnings == []
    assert [draft.invoice_number for draft in drafts] == ["INV-100", "INV-200"]
    assert drafts[0].supplier_name == "Northwind"
    assert drafts[0].total == Decimal("11")
    assert drafts[1].tax is None
    assert drafts[0].line_items is None


def test_description_suffixes_are_not_quantities() -> None:
    text = "\n".join(
        [
            "Description Qty Unit price Amount",
            "Equipment service package 18 1 30.00 30.00",
            "Mounting kit 2 20.00 40.00",
        ]
    )
    rows, warnings = _choose_tables(text, [[["Equipment service package"]]])
    assert warnings
    assert rows[0][1:] == [
        ["Equipment service package 18", "1", "30.00", "30.00"],
        ["Mounting kit", "2", "20.00", "40.00"],
    ]
    items = lines_from_tables([_model("page:1", text, tables=[{"rows": rows[0]}])])
    assert items[0].description == "Equipment service package 18"
    assert items[0].quantity == Decimal("1")
    assert items[1].quantity == Decimal("2")


def test_a_consistent_line_has_no_quantity_finding_and_a_bad_line_does() -> None:
    consistent = _money_draft(Decimal("1"), Decimal("10.00"), Decimal("10.00"))
    assert "VAL-005" not in {item.rule_id for item in validate_invoice(consistent, duplicate=False)}
    broken = _money_draft(Decimal("2"), Decimal("10.00"), Decimal("15.00"))
    findings = [
        item for item in validate_invoice(broken, duplicate=False) if item.rule_id == "VAL-005"
    ]
    assert findings
    assert "Cable" in findings[0].message
    assert "difference" in findings[0].message


def test_an_empty_model_result_is_not_a_financial_invoice() -> None:
    assert _persistable(InvoiceDraft()) is False
    assert _persistable(InvoiceDraft(document_type="non_invoice")) is True


def test_a_complete_text_invoice_does_not_call_the_model() -> None:
    draft = InvoiceDraft(
        invoice_number="INV-1",
        total=Decimal("10.00"),
        line_items=[
            LineItemDraft(description="Cable", quantity=Decimal("1"), line_amount=Decimal("10"))
        ],
        segment_keys=["page:1"],
    )

    class RejectingProvider:
        def available(self) -> bool:
            return True

        def extract(self, context: str) -> InvoiceDraft:
            raise AssertionError(context)

    result = _maybe_model(
        RejectingProvider(), draft, [_model("page:1", "Invoice number: INV-1")]
    )
    assert result is draft


def test_a_file_named_like_an_invoice_stays_a_non_invoice(tmp_path: Path) -> None:
    path = tmp_path / "invoice.pdf"
    path.write_bytes(build_text_pdf(["Warehouse meeting notes for Tuesday."]))
    drafts = _drafts(_stored(path))
    assert [draft.document_type for draft in drafts] == ["non_invoice"]
    assert drafts[0].invoice_number is None
    assert drafts[0].total is None


def test_financial_wording_without_a_number_or_total_stays_financial() -> None:
    notes = extract_labeled(group_segments([_model("page:1", "Warehouse meeting notes.")])[0])
    report = extract_labeled(
        group_segments([_model("page:1", "Quarterly operations report for the warehouse team.")])[0]
    )
    incomplete = extract_labeled(
        group_segments(
            [_model("page:1", "INVOICE\nSupplier: Northwind\nDescription of services follows.")]
        )[0]
    )
    receipt = extract_labeled(
        group_segments([_model("page:1", "Receipt\nSupplier: Northwind\nPaid in full.")])[0]
    )
    assert notes.document_type == "non_invoice"
    assert report.document_type == "non_invoice"
    assert incomplete.document_type == "invoice"
    assert incomplete.invoice_number is None
    assert incomplete.total is None
    assert receipt.document_type == "receipt"


def test_same_invoice_number_with_different_suppliers_stays_separate() -> None:
    first = _model("page:1", "Invoice number: INV-1\nSupplier: Northwind\nTotal: 10.00")
    second = _model("page:2", "Invoice number: INV-1\nSupplier: Contoso\nTotal: 12.00")
    spans = group_segments([first, second])
    assert len(spans) == 2
    assert [span.supplier_name for span in spans] == ["Northwind", "Contoso"]


def test_continuation_page_keeps_line_items_without_a_repeated_header() -> None:
    header = "\n".join(
        [
            "Invoice number: EV-0300",
            "Supplier: Northwind Traders",
            "Description Qty Unit price Amount",
            "Continued on next page",
        ]
    )
    body = "\n".join(
        [
            "Invoice number: EV-0300",
            "Supplier: Northwind Traders",
            "Service item 1 1 10.00 10.00",
            "Service item 2 1 11.00 11.00",
            "Subtotal: 21.00",
            "Total: 21.00",
        ]
    )
    draft = extract_labeled(
        group_segments([_model("page:1", header), _model("page:2", body)])[0]
    )
    assert [item.description for item in draft.line_items or []] == [
        "Service item 1",
        "Service item 2",
    ]


def test_a_repeated_header_does_not_duplicate_line_items() -> None:
    first = "\n".join(
        [
            "Invoice number: EV-1",
            "Supplier: Northwind Traders",
            "Description Qty Unit price Amount",
            "Cable 1 10.00 10.00",
            "Continued on next page",
        ]
    )
    second = "\n".join(
        [
            "Invoice number: EV-1",
            "Supplier: Northwind Traders",
            "Description Qty Unit price Amount",
            "Cable 1 10.00 10.00",
            "Total: 10.00",
        ]
    )
    spans = group_segments([_model("page:1", first), _model("page:2", second)])
    assert len(spans) == 1
    draft = extract_labeled(spans[0])
    assert [item.description for item in draft.line_items or []] == ["Cable"]


def test_a_different_table_layout_is_not_read_with_the_previous_schema() -> None:
    first = "\n".join(
        [
            "Invoice number: EV-1",
            "Supplier: Northwind Traders",
            "Description Qty Unit price Amount",
            "Cable 1 10.00 10.00",
        ]
    )
    second = "\n".join(
        [
            "Description Qty Discount Amount",
            "Cable 2 10.00 1.00 19.00",
            "Total: 19.00",
        ]
    )
    draft = extract_labeled(
        group_segments([_model("page:1", first), _model("page:2", second)])[0]
    )
    assert [item.description for item in draft.line_items or []] == ["Cable"]
    assert draft.line_items[0].quantity == Decimal("1")


def test_a_missing_quantity_is_not_invented() -> None:
    text = "\n".join(
        [
            "Invoice number: EV-1",
            "Supplier: Northwind Traders",
            "Description Qty Unit price Amount",
            "Cable 10.00",
            "Total: 10.00",
        ]
    )
    draft = extract_labeled(group_segments([_model("page:1", text)])[0])
    assert draft.line_items in (None, [])


def test_narrative_money_stays_an_invoice_without_an_invented_number() -> None:
    text = (
        "Please pay Harbor Desk Co 440.00 USD for 4 chairs supplied by "
        "Northwind Traders on 2026-03-03. Reference A-19."
    )
    draft = extract_labeled(group_segments([_model("page:1", text)])[0])
    assert draft.document_type == "invoice"
    assert draft.invoice_number is None
    pounds = extract_labeled(
        group_segments(
            [
                _model(
                    "page:1",
                    "Litware Studio billed Summit Clinics 90 pounds for one visit, reference B-7.",
                )
            ]
        )[0]
    )
    assert pounds.document_type == "invoice"
    assert pounds.invoice_number is None
    assert draft.method == "deterministic"

    class RecordingProvider:
        def available(self) -> bool:
            return True

        def extract(self, context: str) -> InvoiceDraft:
            assert "440.00" in context
            return InvoiceDraft(document_type="invoice", invoice_number="A-19", method="llm")

    modeled = _maybe_model(RecordingProvider(), draft, [_model("page:1", text)])
    assert modeled.method == "llm"
    assert modeled.invoice_number == "A-19"


def test_a_continued_page_with_the_same_identity_stays_together() -> None:
    first = _model("page:1", "Invoice number: INV-7\nSupplier: Northwind\nContinued on next page")
    second = _model("page:2", "Invoice number: INV-7\nSupplier: Northwind\nTotal: 10.00")
    spans = group_segments([first, second])
    assert len(spans) == 1
    assert [segment.segment_key for segment in spans[0].segments] == ["page:1", "page:2"]


def test_extra_numeric_columns_are_not_interpreted_as_quantity() -> None:
    text = "\n".join(
        [
            "Description Qty Unit price Amount",
            "Cable 2 10.00 1.00 19.00",
        ]
    )
    rows, warnings = _choose_tables(text, [[["Cable"]]])
    assert rows == [[["Cable"]]]
    assert warnings
    assert "not recovered" in warnings[0]


def test_legacy_xls_uses_structured_headers(tmp_path: Path) -> None:
    xlwt = pytest.importorskip("xlwt")
    path = tmp_path / "legacy.xls"
    workbook = xlwt.Workbook()
    sheet = workbook.add_sheet("Invoices")
    for index, header in enumerate(
        ["invoice_number", "invoice_date", "supplier_name", "total", "currency"]
    ):
        sheet.write(0, index, header)
    sheet.write(1, 0, "INV-LEGACY-1")
    sheet.write(1, 1, "2026-11-20")
    sheet.write(1, 2, "Northwind")
    sheet.write(1, 3, "42.00")
    sheet.write(1, 4, "USD")
    workbook.save(str(path))
    drafts, warnings = extract_tables(_stored(path))
    assert warnings == []
    assert len(drafts) == 1
    assert drafts[0].invoice_number == "INV-LEGACY-1"
    assert drafts[0].supplier_name == "Northwind"
    assert drafts[0].total == Decimal("42.00")
    assert drafts[0].method == "deterministic"


def test_demo_pack_extraction_and_reconciliation() -> None:
    if not PACK.is_dir():
        pytest.skip("Demo pack is not available on this machine")
    documents = PACK / "documents"
    doc3 = _invoices(documents / "DOC_003.pdf")
    assert len(doc3) == 1
    assert "more than one invoice number" not in " ".join(doc3[0].warnings)
    assert doc3[0].subtotal == Decimal("250.00")
    assert doc3[0].tax == Decimal("25.00")
    assert doc3[0].total == Decimal("300.00")
    rules = {item.rule_id for item in validate_invoice(doc3[0], duplicate=False)}
    assert "VAL-007" in rules
    messages = [item.message for item in validate_invoice(doc3[0], duplicate=False)]
    assert any("difference 25.00" in message for message in messages)

    doc4 = _invoices(documents / "DOC_004.pdf")
    assert len(doc4) == 1
    assert doc4[0].invoice_number == "INV-2026-0105"
    assert doc4[0].supplier_name == "Cobalt Systems Ltd"
    assert doc4[0].subtotal == Decimal("1305.00")
    assert doc4[0].tax == Decimal("130.50")
    assert doc4[0].total == Decimal("1435.50")
    assert doc4[0].line_items is not None
    assert len(doc4[0].line_items) == 18
    assert [line.quantity for line in doc4[0].line_items] == [Decimal("1")] * 18
    assert any(line.description and line.description.endswith("18") for line in doc4[0].line_items)
    verified = verify_draft(doc4[0], _stored(documents / "DOC_004.pdf"))
    pages = {item.page_number for item in verified.evidence if item.page_number is not None}
    assert pages == {1, 2}
    assert "VAL-005" not in {item.rule_id for item in validate_invoice(doc4[0], duplicate=False)}

    doc5 = _invoices(documents / "DOC_005.pdf")
    assert len(doc5) == 2

    workbook = _invoices(documents / "DOC_012.xlsx")
    assert len(workbook) == 3
    by_number = {draft.invoice_number: draft for draft in workbook}
    assert by_number["INV-2026-0101"].supplier_name == "Blue Harbor Networks Ltd"
    assert by_number["INV-2026-0101"].total == Decimal("770.00")
    assert by_number["INV-2026-0102"].supplier_name == "Maple Office Supplies Ltd"
    assert by_number["INV-2026-0102"].total == Decimal("924.00")
    assert by_number["INV-2026-0199"].supplier_name == "Redwood Stationery Ltd"
    assert by_number["INV-2026-0199"].total == Decimal("88.00")
    assert all(draft.line_items is None for draft in workbook)
    assert all(draft.method == "deterministic" for draft in workbook)

    csv_invoices = _invoices(documents / "DOC_013.csv")
    assert len(csv_invoices) == 4
    assert any(draft.tax is None for draft in csv_invoices)

    mapping = _drafts(_stored(PACK / "reference_only" / "filename_mapping.csv"))
    assert [draft.document_type for draft in mapping] == ["non_invoice"]
    assert mapping[0].invoice_number is None

    doc1 = _invoices(documents / "DOC_001.pdf")
    doc11 = _invoices(documents / "DOC_011.pdf")
    first = _compare(doc4, doc5)
    assert first["matched"] == 0
    assert first["unmatched_source"] == 1
    assert first["unmatched_reference"] == 2
    second = _compare(doc1, doc11)
    assert second["matched"] == 1
    assert second["subtotal"] == Decimal("50.00") or second["subtotal"] == Decimal("-50.00")
    assert second["tax"] == Decimal("5.00") or second["tax"] == Decimal("-5.00")
    assert abs(second["total"]) == Decimal("55.00")
    third = _compare(doc1, workbook)
    assert third["matched"] == 1
    assert third["unmatched_reference"] == 2
    assert abs(third["total"]) == Decimal("55.00")
    fourth = _compare(doc5, workbook)
    assert fourth["matched"] == 1
    assert fourth["unmatched_source"] == 1
    assert fourth["unmatched_reference"] == 2


def test_bulk_pdf_keeps_page_count_and_recovers_incomplete_tables() -> None:
    if not PACK.is_dir():
        pytest.skip("Demo pack is not available on this machine")
    segments = list(iter_pdf_segments(PACK / "documents" / "DOC_018.pdf", limits()))
    assert len(segments) == 100
    assert segments[-1].page_number == 100
    page = segments[9]
    descriptions = [
        row[0]
        for table in page.tables
        for row in table.rows[1:]
        if row and row[0]
    ]
    assert descriptions == ["Industrial cable", "Mounting kit", "Service fee"]
    assert any("recovered from the page text" in warning for warning in page.warnings)
    assert "Industrial cable" in page.text


def _money_draft(quantity: Decimal, price: Decimal, amount: Decimal) -> InvoiceDraft:
    return InvoiceDraft(
        document_type="invoice",
        invoice_number="INV-1",
        supplier_name="Northwind",
        subtotal=amount,
        tax=Decimal("0.00"),
        total=amount,
        currency="USD",
        line_items=[
            LineItemDraft(
                description="Cable",
                quantity=quantity,
                unit_price=price,
                line_amount=amount,
            )
        ],
    )


def _invoices(path: Path) -> list[InvoiceDraft]:
    drafts = [draft for draft in _drafts(_stored(path)) if draft.document_type != "non_invoice"]
    return [verify_draft(draft, _stored(path)) for draft in drafts]


def _stored(path: Path) -> list[DocumentSegment]:
    document_id = uuid.uuid4()
    stored: list[DocumentSegment] = []
    for content in _parse(path):
        stored.append(
            DocumentSegment(
                id=uuid.uuid4(),
                document_id=document_id,
                segment_key=content.segment_key,
                sequence=content.sequence,
                content_type=content.content_type,
                extraction_method=content.extraction_method,
                text=content.text,
                tables=[table.model_dump() for table in content.tables],
                page_number=content.page_number,
                sheet_name=content.sheet_name,
                source_references=[],
                warnings=list(content.warnings),
            )
        )
    return stored


def _parse(path: Path) -> list[ContentSegment]:
    if path.suffix.lower() == ".pdf":
        return list(iter_pdf_segments(path, limits()))
    if path.suffix.lower() == ".xlsx":
        return list(iter_xlsx_segments(path, limits()))
    if path.suffix.lower() == ".xls":
        return list(iter_xls_segments(path, limits()))
    return list(iter_csv_segments(path, limits()))


def _model(
    key: str,
    text: str,
    *,
    content_type: str = "page",
    tables: list[dict[str, object]] | None = None,
) -> DocumentSegment:
    return DocumentSegment(
        id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        segment_key=key,
        sequence=1,
        content_type=content_type,
        extraction_method="native_pdf",
        text=text,
        tables=tables or [],
        source_references=[],
        warnings=[],
    )


def _compare(source: list[InvoiceDraft], reference: list[InvoiceDraft]) -> dict[str, Decimal | int]:
    matches = match_records(
        [_record(draft, "source", index) for index, draft in enumerate(source)],
        [_record(draft, "reference", index) for index, draft in enumerate(reference)],
    )
    counted = Counter(match.status for match in matches)
    for status in ("matched", "unmatched_source", "unmatched_reference", "ambiguous"):
        counted.setdefault(status, 0)
    totals = {"subtotal": Decimal("0"), "tax": Decimal("0"), "total": Decimal("0")}
    for match in matches:
        for item in match.differences:
            if item.field_name in totals and item.difference is not None:
                totals[item.field_name] = Decimal(item.difference)
    return {**counted, **totals}


def _record(draft: InvoiceDraft, document_id: str, index: int) -> InvoiceRecord:
    return InvoiceRecord(
        invoice_id=f"{document_id}-{index}",
        document_id=document_id,
        invoice_number=draft.invoice_number,
        supplier_name=draft.supplier_name,
        customer_name=draft.customer_name,
        invoice_date=draft.invoice_date,
        currency=draft.currency,
        subtotal=draft.subtotal,
        tax=draft.tax,
        total=draft.total,
        lines=tuple(
            LineRecord(
                identifier=line.item_identifier,
                description=line.description,
                quantity=line.quantity,
                unit_price=line.unit_price,
                line_amount=line.line_amount,
            )
            for line in draft.line_items or []
        ),
    )
