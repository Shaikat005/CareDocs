"""XLSX and XLS extraction.

Formulas are not executed. XLSX stores the formula expression and warns when a
cached result is not being read. XLS libraries expose cached values without the
formula expression, so that limitation is recorded instead of recalculating
the cell. Strings are preserved, including identifiers with leading zeros.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import pandas as pd
import xlrd
from openpyxl import load_workbook
from openpyxl.cell.cell import Cell
from openpyxl.utils import get_column_letter

from app.processing.contracts import ContentSegment, ExtractedTable, SourceReference
from app.processing.exceptions import ResourceLimitExceeded, SpreadsheetParserFailure
from app.processing.limits import ProcessingLimits

_FORMULA_WARNING = "Formula expressions were preserved and were not executed."
_XLS_FORMULA_WARNING = (
    "Legacy XLS files expose cached formula results. Formulas were not executed, "
    "and the original expression is not available separately."
)


def iter_xlsx_segments(path: Path, limits: ProcessingLimits) -> Iterator[ContentSegment]:
    # Stored files have no suffix. openpyxl rejects a path whose extension is not .xlsx.
    handle = path.open("rb")
    try:
        read_only = path.stat().st_size > 5_000_000
        workbook = load_workbook(handle, read_only=read_only, data_only=False)
    except Exception as exc:
        handle.close()
        raise SpreadsheetParserFailure("The XLSX workbook could not be parsed.") from exc
    try:
        sheets = list(workbook.worksheets)
        if len(sheets) > limits.max_sheets:
            raise ResourceLimitExceeded(
                f"The workbook has {len(sheets)} sheets, above the limit of {limits.max_sheets}."
            )
        for index, sheet in enumerate(sheets, start=1):
            segment = _xlsx_sheet(sheet, index, limits)
            segment.total_units = len(sheets)
            yield segment
    finally:
        workbook.close()
        handle.close()


def iter_xls_segments(path: Path, limits: ProcessingLimits) -> Iterator[ContentSegment]:
    try:
        workbook = xlrd.open_workbook(str(path), on_demand=True)
    except Exception as exc:
        raise SpreadsheetParserFailure("The XLS workbook could not be parsed.") from exc
    try:
        if workbook.nsheets > limits.max_sheets:
            raise ResourceLimitExceeded(
                f"The workbook has too many sheets (limit {limits.max_sheets})."
            )
        for index in range(workbook.nsheets):
            sheet = workbook.sheet_by_index(index)
            segment = _xls_sheet(workbook, sheet, index + 1, limits)
            segment.total_units = workbook.nsheets
            yield segment
    finally:
        workbook.release_resources()


def _xlsx_sheet(sheet: object, index: int, limits: ProcessingLimits) -> ContentSegment:
    title = str(getattr(sheet, "title", f"Sheet{index}"))
    rows: list[list[str | None]] = []
    references: list[SourceReference] = []
    warnings: list[str] = []
    formula_seen = False
    max_row = min(int(getattr(sheet, "max_row", 0) or 0), limits.max_rows)
    max_column = int(getattr(sheet, "max_column", 0) or 0)
    if int(getattr(sheet, "max_row", 0) or 0) > limits.max_rows:
        warnings.append(f"Rows after {limits.max_rows} were not read.")
    merged = getattr(getattr(sheet, "merged_cells", None), "ranges", None)
    if merged:
        warnings.append("Merged cells are represented by the top-left value only.")
    for row in sheet.iter_rows(max_row=max_row or None, max_col=max_column or None):  # type: ignore[attr-defined]
        if len(rows) >= limits.max_rows:
            break
        values: list[str | None] = []
        for cell in row:
            text, kind = _xlsx_value(cell)
            if kind == "formula":
                formula_seen = True
            values.append(text)
            if text is not None and len(references) < 2000:
                references.append(
                    SourceReference(
                        sheet_name=title,
                        row_number=int(cell.row),
                        cell_address=str(cell.coordinate),
                    )
                )
        if any(value is not None for value in values):
            rows.append(values)
    if formula_seen:
        warnings.append(_FORMULA_WARNING)
    return _sheet_segment(title, index, rows, references, warnings)


def _xlsx_value(cell: Cell) -> tuple[str | None, str]:
    value = cell.value
    if value is None:
        return None, "empty"
    if cell.data_type == "f":
        return str(value), "formula"
    if isinstance(value, bool):
        return "true" if value else "false", "boolean"
    if isinstance(value, datetime | date):
        return value.isoformat(), "date"
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value), "number"
    if isinstance(value, float):
        return _format_number(value, str(cell.number_format or "")), "number"
    return str(value), "string"


def _xls_sheet(
    workbook: xlrd.book.Book, sheet: xlrd.sheet.Sheet, index: int, limits: ProcessingLimits
) -> ContentSegment:
    warnings = [_XLS_FORMULA_WARNING]
    if sheet.nrows > limits.max_rows:
        warnings.append(f"Rows after {limits.max_rows} were not read.")
    if sheet.merged_cells:
        warnings.append("Merged cells are represented by the top-left value only.")
    rows: list[list[str | None]] = []
    references: list[SourceReference] = []
    row_count = min(sheet.nrows, limits.max_rows)
    for row_index in range(row_count):
        values: list[str | None] = []
        for column in range(sheet.ncols):
            cell = sheet.cell(row_index, column)
            text = _xls_value(workbook, cell)
            values.append(text)
            if text is not None and len(references) < 2000:
                references.append(
                    SourceReference(
                        sheet_name=sheet.name,
                        row_number=row_index + 1,
                        cell_address=f"{_column_name(column)}{row_index + 1}",
                    )
                )
        if any(value is not None for value in values):
            rows.append(values)
    return _sheet_segment(sheet.name, index, rows, references, warnings)


def _xls_value(workbook: xlrd.book.Book, cell: xlrd.sheet.Cell) -> str | None:
    if cell.ctype in {xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK}:
        return None
    if cell.ctype == xlrd.XL_CELL_TEXT:
        return str(cell.value)
    if cell.ctype == xlrd.XL_CELL_BOOLEAN:
        return "true" if cell.value else "false"
    if cell.ctype == xlrd.XL_CELL_DATE:
        try:
            converted = xlrd.xldate_as_datetime(cell.value, workbook.datemode)
        except xlrd.XLDateError:
            return str(cell.value)
        return str(converted.isoformat())
    if cell.ctype == xlrd.XL_CELL_NUMBER:
        if float(cell.value).is_integer():
            return str(int(cell.value))
        return _format_number(float(cell.value), "")
    if cell.ctype == xlrd.XL_CELL_ERROR:
        return None
    return str(cell.value)


def _format_number(value: float, number_format: str) -> str:
    if number_format in {"0", "#,##0"} and float(value).is_integer():
        return str(int(value))
    rendered = format(Decimal(str(value)), "f")
    if "." in rendered:
        rendered = rendered.rstrip("0").rstrip(".")
    return rendered or "0"


def _sheet_segment(
    name: str,
    index: int,
    rows: list[list[str | None]],
    references: list[SourceReference],
    warnings: list[str],
) -> ContentSegment:
    table_id = f"sheet-{index}"
    text = _rows_as_text(rows)
    for reference in references:
        reference.table_id = table_id
    return ContentSegment(
        segment_key=f"sheet:{index}",
        sequence=index,
        content_type="sheet",
        sheet_name=name,
        row_start=1 if rows else None,
        row_end=len(rows) or None,
        extraction_method="spreadsheet",
        text=text,
        tables=[ExtractedTable(table_id=table_id, rows=rows)] if rows else [],
        source_references=references,
        warnings=warnings,
    )


def _rows_as_text(rows: list[list[str | None]]) -> str:
    if not rows:
        return ""
    width = max(len(row) for row in rows)
    aligned = [row + [None] * (width - len(row)) for row in rows]
    headers = [cell or f"column_{index + 1}" for index, cell in enumerate(aligned[0])]
    if len(aligned) == 1:
        return " | ".join(cell or "" for cell in aligned[0])
    frame = pd.DataFrame(aligned[1:], columns=headers)
    rendered = frame.to_csv(index=False)
    return str(rendered)


def _column_name(index: int) -> str:
    return str(get_column_letter(index + 1))
