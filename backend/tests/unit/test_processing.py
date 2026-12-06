"""Parser, routing, and file-identification tests."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from openpyxl import Workbook
from PIL import Image

from app.processing.csv_processor import iter_csv_segments
from app.processing.detector import FileKind, detect_file
from app.processing.exceptions import (
    CorruptedDocument,
    EmptyDocument,
    EncryptedDocument,
    SignatureMismatch,
    UnsupportedDocument,
)
from app.processing.image import iter_image_segments
from app.processing.limits import ProcessingLimits
from app.processing.ocr import normalize_tesseract_data
from app.processing.pdf import iter_pdf_segments
from app.processing.preprocessing import prepare_for_ocr, rotate_right_angles
from app.processing.routing import route_pdf_page
from app.processing.spreadsheet import iter_xls_segments, iter_xlsx_segments
from tests.fixtures.pdfgen import build_text_pdf


def limits() -> ProcessingLimits:
    return ProcessingLimits(
        max_pages=1000,
        max_frames=20,
        max_sheets=10,
        max_rows=1000,
        max_image_pixels=5_000_000,
        max_zip_bytes=20_000_000,
        max_zip_ratio=50,
        csv_batch_rows=2,
        ocr_language="eng",
        ocr_dpi=150,
        ocr_timeout_seconds=20,
        ocr_page_segmentation_mode=6,
        min_native_chars=10,
    )


def test_native_pdf_route_skips_ocr_when_text_is_sufficient() -> None:
    method, warnings = route_pdf_page(
        text="Invoice INV-100 Total 115.00", image_area_ratio=0.1, min_chars=20
    )
    assert method == "native_pdf"
    assert warnings == []


def test_short_clean_text_without_an_image_stays_native() -> None:
    method, warnings = route_pdf_page(text="INV-42", image_area_ratio=0.0, min_chars=40)
    assert method == "native_pdf"
    assert warnings == []


def test_an_empty_page_without_an_image_stays_native() -> None:
    method, _warnings = route_pdf_page(text="", image_area_ratio=0.0, min_chars=40)
    assert method == "native_pdf"


def test_an_empty_page_with_an_image_uses_ocr() -> None:
    method, _warnings = route_pdf_page(text="", image_area_ratio=0.6, min_chars=40)
    assert method == "ocr"


def test_thin_text_over_a_large_image_is_compared_and_not_concatenated() -> None:
    method, warnings = route_pdf_page(
        text="Invoice line " + ("x" * 12), image_area_ratio=0.95, min_chars=20
    )
    assert method == "hybrid"
    assert warnings


def test_file_signature_must_match_the_extension(tmp_path: Path) -> None:
    path = tmp_path / "notes.pdf"
    path.write_bytes(b"this is not a pdf")
    with pytest.raises(SignatureMismatch):
        detect_file(path, "notes.pdf", byte_size=path.stat().st_size, max_bytes=1000)
    empty = tmp_path / "empty.pdf"
    empty.write_bytes(b"")
    with pytest.raises(EmptyDocument):
        detect_file(empty, "empty.pdf", byte_size=0, max_bytes=1000)
    other = tmp_path / "notes.exe"
    other.write_bytes(b"MZ")
    with pytest.raises(UnsupportedDocument):
        detect_file(other, "notes.exe", byte_size=2, max_bytes=1000)


def test_digital_pdf_text_is_extracted_without_ocr(tmp_path: Path) -> None:
    path = tmp_path / "invoice.pdf"
    path.write_bytes(build_text_pdf(["Invoice INV-1001 Total 115.00", "Page two continues"]))
    segments = list(iter_pdf_segments(path, limits()))
    assert [segment.page_number for segment in segments] == [1, 2]
    assert all(segment.extraction_method == "native_pdf" for segment in segments)
    assert "INV-1001" in segments[0].text
    assert segments[0].source_references


def test_csv_preserves_identifiers_and_warns_on_short_rows(tmp_path: Path) -> None:
    path = tmp_path / "records.csv"
    path.write_text("invoice,amount\nINV-001,10\nINV-002\n", encoding="utf-8")
    kind = detect_file(path, "records.csv", byte_size=path.stat().st_size, max_bytes=1000)
    assert kind is FileKind.CSV
    segments = list(iter_csv_segments(path, limits()))
    assert len(segments) == 2
    assert "INV-001" in segments[0].text
    assert any("fields" in warning for warning in segments[1].warnings)


def test_xlsx_reads_every_sheet_and_preserves_leading_zeros(tmp_path: Path) -> None:
    path = tmp_path / "book.xlsx"
    workbook = Workbook()
    first = workbook.active
    assert first is not None
    first.title = "Invoices"
    first["A1"] = "invoice"
    first["B1"] = "amount"
    first["A2"] = "00123"
    first["B2"] = 10
    first["C2"] = "=B2*2"
    second = workbook.create_sheet("Notes")
    second["A1"] = "hello"
    workbook.save(path)
    segments = list(iter_xlsx_segments(path, limits()))
    assert [segment.sheet_name for segment in segments] == ["Invoices", "Notes"]
    assert segments[0].tables[0].rows[1][0] == "00123"
    assert any("Formula" in warning for warning in segments[0].warnings)
    stored = tmp_path / "stored-without-suffix"
    stored.write_bytes(path.read_bytes())
    stored_segments = list(iter_xlsx_segments(stored, limits()))
    assert [segment.sheet_name for segment in stored_segments] == ["Invoices", "Notes"]


def test_xls_reads_a_real_workbook(tmp_path: Path) -> None:
    xlwt = pytest.importorskip("xlwt")
    path = tmp_path / "legacy.xls"
    workbook = xlwt.Workbook()
    sheet = workbook.add_sheet("Ledger")
    sheet.write(0, 0, "invoice")
    sheet.write(1, 0, "INV-9")
    other = workbook.add_sheet("Emptyish")
    other.write(0, 0, "note")
    workbook.save(str(path))
    segments = list(iter_xls_segments(path, limits()))
    assert [segment.sheet_name for segment in segments] == ["Ledger", "Emptyish"]
    assert "INV-9" in segments[0].text


def test_ocr_normalization_drops_invalid_confidence() -> None:
    result = normalize_tesseract_data(
        {
            "text": ["Invoice", "", "100"],
            "conf": ["90", "-1", "80"],
            "left": [1, 2, 3],
            "top": [4, 5, 6],
            "width": [10, 0, 8],
            "height": [12, 0, 9],
        }
    )
    assert result.text == "Invoice 100"
    assert result.mean_confidence == 85
    assert result.words[0].confidence == 90


def test_rotation_and_transparent_png_preprocessing() -> None:
    image = Image.new("RGB", (40, 80), "white")
    turned = rotate_right_angles(image, 90)
    assert turned.size == (80, 40)
    transparent = Image.new("RGBA", (30, 30), (0, 0, 0, 0))
    prepared, strategy = prepare_for_ocr(transparent, "baseline", max_pixels=1_000_000)
    assert prepared.mode == "L"
    assert "flatten" in strategy


def test_semicolon_csv_is_accepted(tmp_path: Path) -> None:
    path = tmp_path / "eu.csv"
    path.write_bytes("invoice;amount\nINV-7;12\ncaf\xe9\n".encode("latin-1"))
    segments = list(iter_csv_segments(path, limits()))
    assert "INV-7" in segments[0].text
    assert "invoice | amount" in segments[0].text or "INV-7" in segments[0].text
    assert any("Windows-1252" in warning for segment in segments for warning in segment.warnings)


def test_tiff_keeps_every_frame_and_ocr_reads_known_text(tmp_path: Path) -> None:
    if shutil.which("tesseract") is None:
        pytest.skip("Tesseract is not installed")
    image = Image.new("RGB", (800, 200), "white")
    # A large, high-contrast line is enough for the English Tesseract model.
    from PIL import ImageDraw, ImageFont

    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default()
    draw.text((20, 40), "INVOICE INV-1001", fill="black", font=font)
    path = tmp_path / "scan.tiff"
    second = Image.new("RGB", (800, 200), "white")
    image.save(path, save_all=True, append_images=[second])
    segments = list(iter_image_segments(path, limits()))
    assert [segment.frame_number for segment in segments] == [1, 2]
    assert "INV" in segments[0].text.upper() or "1001" in segments[0].text


def test_truncated_pdf_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "truncated.pdf"
    path.write_bytes(b"%PDF-1.7\nThis is intentionally truncated synthetic test data.\n")
    with pytest.raises(CorruptedDocument, match="incomplete"):
        list(iter_pdf_segments(path, limits()))


def test_encrypted_pdf_is_rejected(tmp_path: Path) -> None:
    from io import BytesIO

    from pypdf import PdfReader, PdfWriter

    writer = PdfWriter()
    writer.append(PdfReader(BytesIO(build_text_pdf(["Secret invoice"]))))
    writer.encrypt("secret")
    path = tmp_path / "locked.pdf"
    with path.open("wb") as handle:
        writer.write(handle)
    with pytest.raises(EncryptedDocument):
        list(iter_pdf_segments(path, limits()))


def test_negative_amounts_are_not_treated_as_formulas(tmp_path: Path) -> None:
    path = tmp_path / "amounts.csv"
    path.write_text("amount\n-12.50\n=2+2\n", encoding="utf-8")
    segments = list(iter_csv_segments(path, limits()))
    text = "\n".join(segment.text for segment in segments)
    warnings = [warning for segment in segments for warning in segment.warnings]
    assert "-12.50" in text
    assert any("Formula-like" in warning for warning in warnings)
