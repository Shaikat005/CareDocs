"""Digital and scanned PDF extraction.

Each page is extracted and then released. The caller persists one segment at a
time, so a long PDF is not assembled into one in-memory document.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path
from typing import NoReturn, cast

import pdfplumber
import pypdfium2 as pdfium
from pdfminer.pdfdocument import PDFEncryptionError
from pdfminer.pdftypes import PDFException
from PIL import Image

from app.processing.contracts import (
    BoundingBox,
    ContentSegment,
    ExtractedTable,
    SourceReference,
)
from app.processing.exceptions import (
    CorruptedDocument,
    EncryptedDocument,
    OcrFailure,
    OcrTimeout,
    PdfParserFailure,
    ResourceLimitExceeded,
)
from app.processing.limits import ProcessingLimits
from app.processing.ocr import recognize
from app.processing.preprocessing import prepare_for_ocr
from app.processing.routing import route_pdf_page

_WORD_LIMIT = 400
_LINE_HEADER = re.compile(r"(?i)^description\s+qty\s+unit\s+price\s+amount\s*$")
_LINE_STOP = re.compile(r"(?i)^(subtotal|tax|total|continued)\b")
_NUMBER_TOKEN = re.compile(r"^-?\d+(?:\.\d+)?$")
_RECOVERED_TABLE = (
    "The detected table did not include every text row, "
    "so columns were recovered from the page text."
)
_AMBIGUOUS_TABLE = (
    "Line columns were not recovered because a row has more numeric values "
    "than quantity, unit price, and amount."
)


def iter_pdf_segments(path: Path, limits: ProcessingLimits) -> Iterator[ContentSegment]:
    _reject_incomplete(path)
    try:
        pdf = pdfplumber.open(path)
    except (PDFEncryptionError, PDFException) as exc:
        _raise_open_error(exc)
    except Exception as exc:
        _raise_open_error(exc)
    try:
        total = len(pdf.pages)
        if total > limits.max_pages:
            raise ResourceLimitExceeded(
                f"The PDF has {total} pages, above the limit of {limits.max_pages}."
            )
        for index, page in enumerate(pdf.pages, start=1):
            try:
                segment = _extract_page(path, page, index, limits)
                segment.total_units = total
                yield segment
            except (OcrTimeout, OcrFailure, PdfParserFailure) as exc:
                failed = _failed_page(index, exc.message)
                failed.total_units = total
                yield failed
            finally:
                flush = getattr(page, "flush_cache", None)
                if callable(flush):
                    flush()
    finally:
        pdf.close()


def _extract_page(
    path: Path,
    page: pdfplumber.page.Page,
    number: int,
    limits: ProcessingLimits,
) -> ContentSegment:
    try:
        text = page.extract_text() or ""
        words = page.extract_words() or []
        tables = page.extract_tables() or []
        images = page.images or []
    except Exception as exc:
        _raise_page_error(exc)
    page_area = max(float(page.width) * float(page.height), 1.0)
    image_area = 0.0
    for image in images:
        width = abs(float(image.get("width", 0) or 0))
        height = abs(float(image.get("height", 0) or 0))
        image_area += width * height
    method, warnings = route_pdf_page(
        text=text,
        image_area_ratio=min(image_area / page_area, 1.0),
        min_chars=limits.min_native_chars,
    )
    if method == "hybrid":
        return _hybrid_segment(
            path,
            number,
            text,
            words,
            tables,
            warnings,
            limits,
            float(page.width),
            float(page.height),
        )
    if method == "native_pdf":
        return _native_segment(
            number,
            text,
            words,
            tables,
            warnings,
            float(page.width),
            float(page.height),
        )
    return _ocr_segment(path, number, limits, warnings)


def _native_segment(
    number: int,
    text: str,
    words: list[dict[str, object]],
    tables: list[list[list[str | None]]],
    warnings: list[str],
    width: float,
    height: float,
) -> ContentSegment:
    if not text.strip() and not tables:
        warnings = [*warnings, "This page has no extractable text."]
    references: list[SourceReference] = []
    if len(words) <= _WORD_LIMIT:
        for word in words:
            raw = str(word.get("text", "")).strip()
            if not raw:
                continue
            start = text.find(raw)
            references.append(
                SourceReference(
                    page_number=number,
                    text_start=start if start >= 0 else None,
                    text_end=start + len(raw) if start >= 0 else None,
                    bounding_box=BoundingBox(
                        coordinate_space="pdfplumber_top_left",
                        x0=_number(word.get("x0")),
                        y0=_number(word.get("top")),
                        x1=_number(word.get("x1")),
                        y1=_number(word.get("bottom")),
                    ),
                )
            )
    elif words:
        warnings = [*warnings, "Word coordinates were omitted because this page has many words."]
    tables, recovery_warnings = _choose_tables(text, tables)
    warnings = [*warnings, *recovery_warnings]
    extracted_tables = [
        _table(number, index, rows) for index, rows in enumerate(tables, start=1) if rows
    ]
    references.append(
        SourceReference(
            page_number=number,
            bounding_box=BoundingBox(
                coordinate_space="pdfplumber_top_left",
                x0=0,
                y0=0,
                x1=width,
                y1=height,
            ),
        )
    )
    return ContentSegment(
        segment_key=f"page:{number}",
        sequence=number,
        content_type="page",
        page_number=number,
        extraction_method="native_pdf",
        text=text,
        tables=extracted_tables,
        source_references=references,
        warnings=warnings,
    )


def _hybrid_segment(
    path: Path,
    number: int,
    text: str,
    words: list[dict[str, object]],
    tables: list[list[list[str | None]]],
    warnings: list[str],
    limits: ProcessingLimits,
    width: float,
    height: float,
) -> ContentSegment:
    native = _native_segment(number, text, words, tables, warnings, width, height)
    try:
        recognized = _ocr_segment(path, number, limits, [])
    except (OcrFailure, OcrTimeout):
        native.extraction_method = "hybrid"
        native.warnings = [
            *native.warnings,
            "OCR could not be compared with the native text, so only the native layer was kept.",
        ]
        return native
    extra = _novel_lines(native.text, recognized.text)
    if extra:
        native.text = native.text.rstrip() + "\n" + extra
        native.warnings = [
            *native.warnings,
            "OCR added lines that were not present in the native text layer.",
        ]
    else:
        native.warnings = [
            *native.warnings,
            "OCR repeated the native text and was not concatenated.",
        ]
    native.extraction_method = "hybrid"
    native.ocr_mean_confidence = recognized.ocr_mean_confidence
    native.preprocessing = recognized.preprocessing
    native.source_references.extend(recognized.source_references)
    return native


def _novel_lines(native: str, recognized: str) -> str:
    folded = native.lower()
    extra: list[str] = []
    for line in recognized.splitlines():
        cleaned = line.strip()
        if len(cleaned) < 2:
            continue
        if cleaned.lower() in folded:
            continue
        extra.append(cleaned)
    return "\n".join(extra)


def _ocr_segment(
    path: Path,
    number: int,
    limits: ProcessingLimits,
    warnings: list[str],
) -> ContentSegment:
    image = _render_page(path, number, limits)
    try:
        _prepared, strategy = prepare_for_ocr(image, "baseline", max_pixels=limits.max_image_pixels)
        result = recognize(
            _prepared,
            language=limits.ocr_language,
            timeout_seconds=limits.ocr_timeout_seconds,
            page_segmentation_mode=limits.ocr_page_segmentation_mode,
        )
        if result.mean_confidence is None or result.mean_confidence < 45:
            enhanced, enhanced_strategy = prepare_for_ocr(
                image, "enhanced", max_pixels=limits.max_image_pixels
            )
            retry = recognize(
                enhanced,
                language=limits.ocr_language,
                timeout_seconds=limits.ocr_timeout_seconds,
                page_segmentation_mode=limits.ocr_page_segmentation_mode,
            )
            if (retry.mean_confidence or 0) > (result.mean_confidence or 0):
                strategy = enhanced_strategy
                result = retry
        references = [
            SourceReference(
                page_number=number,
                bounding_box=BoundingBox(
                    coordinate_space="image_pixels_top_left",
                    x0=float(word.x),
                    y0=float(word.y),
                    x1=float(word.x + word.width),
                    y1=float(word.y + word.height),
                ),
            )
            for word in result.words[:_WORD_LIMIT]
        ]
        page_warnings = list(warnings)
        if result.mean_confidence is not None and result.mean_confidence < 45:
            page_warnings.append(
                "OCR confidence is low and is not a probability that a field is correct."
            )
        if not result.text.strip():
            page_warnings.append("OCR did not recognize text on this page.")
        return ContentSegment(
            segment_key=f"page:{number}",
            sequence=number,
            content_type="page",
            page_number=number,
            extraction_method="ocr",
            text=result.text,
            source_references=references,
            ocr_mean_confidence=result.mean_confidence,
            warnings=page_warnings,
            preprocessing=strategy,
        )
    finally:
        image.close()


def _render_page(path: Path, number: int, limits: ProcessingLimits) -> Image.Image:
    scale = limits.ocr_dpi / 72
    document = pdfium.PdfDocument(str(path))
    try:
        if len(document) < number:
            raise CorruptedDocument("The PDF page could not be rendered.")
        page = document[number - 1]
        try:
            bitmap = page.render(scale=scale)
            try:
                image = bitmap.to_pil()
            finally:
                bitmap.close()
        finally:
            page.close()
    except pdfium.PdfiumError as exc:
        message = str(exc).lower()
        if "password" in message or "encrypt" in message:
            raise EncryptedDocument("The PDF is encrypted and cannot be read.") from exc
        raise PdfParserFailure("The PDF page could not be rendered.") from exc
    finally:
        document.close()
    if image.width * image.height > limits.max_image_pixels:
        image.close()
        raise ResourceLimitExceeded("The rendered page exceeds the configured pixel budget.")
    rendered = image.convert("RGB") if image.mode not in {"RGB", "L"} else image
    return cast(Image.Image, rendered)


def _number(value: object) -> float:
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 0.0


def _choose_tables(
    text: str, tables: list[list[list[str | None]]]
) -> tuple[list[list[list[str | None]]], list[str]]:
    recovered, ambiguous = _recover_line_rows(text)
    if ambiguous:
        return tables, [_AMBIGUOUS_TABLE]
    detected_rows = sum(max(0, len(table) - 1) for table in tables)
    detected_columns = max((len(row) for table in tables for row in table[:1] if row), default=0)
    if recovered and (len(recovered) - 1 > detected_rows or detected_columns < 2):
        return [recovered], [_RECOVERED_TABLE]
    return tables, []


def split_description_line(line: str) -> tuple[tuple[str, str, str, str] | None, bool]:
    """Split description, quantity, unit price, and amount from one text line.

    A description may contain a number. More than one price and one amount is
    ambiguous, and this function does not guess a quantity for that line.
    """
    parts = line.split()
    numeric_tail = 0
    for token in reversed(parts):
        if _NUMBER_TOKEN.match(token) is None:
            break
        numeric_tail += 1
    decimal_tail = 0
    for token in reversed(parts[-numeric_tail:] if numeric_tail else []):
        if "." not in token:
            break
        decimal_tail += 1
    if decimal_tail > 2 or (decimal_tail == 0 and numeric_tail > 3):
        return None, True
    if len(parts) < 4 or numeric_tail < 3:
        return None, False
    amount, price, quantity = parts[-1], parts[-2], parts[-3]
    description = " ".join(parts[:-3]).strip()
    if not description:
        return None, False
    return (description, quantity, price, amount), False


def _recover_line_rows(text: str) -> tuple[list[list[str | None]] | None, bool]:
    """Split a four-column line. Extra trailing numbers make the row ambiguous."""
    lines = [line.strip() for line in text.splitlines()]
    start = next((index for index, line in enumerate(lines) if _LINE_HEADER.match(line)), None)
    if start is None:
        return None, False
    rows: list[list[str | None]] = [["Description", "Qty", "Unit price", "Amount"]]
    for line in lines[start + 1 :]:
        if not line or _LINE_STOP.match(line):
            if line and _LINE_STOP.match(line):
                break
            continue
        parsed, ambiguous = split_description_line(line)
        if ambiguous:
            return None, True
        if parsed is None:
            continue
        rows.append(list(parsed))
    if len(rows) < 2:
        return None, False
    return rows, False


def _table(page_number: int, index: int, rows: list[list[str | None]]) -> ExtractedTable:
    normalized: list[list[str | None]] = []
    for row in rows:
        normalized.append(
            [None if cell is None or str(cell).strip() == "" else str(cell) for cell in row]
        )
    return ExtractedTable(table_id=f"page-{page_number}-table-{index}", rows=normalized)


def _failed_page(number: int, message: str) -> ContentSegment:
    return ContentSegment(
        segment_key=f"page:{number}",
        sequence=number,
        content_type="page",
        page_number=number,
        extraction_method="ocr",
        warnings=[message],
        failed=True,
    )


def _is_encrypted(exc: Exception) -> bool:
    names = [type(exc).__name__]
    names.extend(type(arg).__name__ for arg in exc.args)
    text = f"{' '.join(names)} {exc}".lower()
    return "encrypt" in text or "password" in text


def _reject_incomplete(path: Path) -> None:
    size = path.stat().st_size
    with path.open("rb") as handle:
        header = handle.read(8)
        if not header.startswith(b"%PDF-"):
            return
        handle.seek(max(0, size - 2048))
        tail = handle.read(2048)
    if b"%%EOF" not in tail:
        raise CorruptedDocument(
            "This PDF is incomplete. The file stops before the end of the document."
        )


def _raise_open_error(exc: Exception) -> NoReturn:
    if _is_encrypted(exc):
        raise EncryptedDocument("The PDF is encrypted and cannot be read.") from exc
    raise CorruptedDocument("The PDF could not be opened.") from exc


def _raise_page_error(exc: Exception) -> NoReturn:
    if _is_encrypted(exc):
        raise EncryptedDocument("The PDF is encrypted and cannot be read.") from exc
    raise PdfParserFailure("A PDF page could not be parsed.") from exc
