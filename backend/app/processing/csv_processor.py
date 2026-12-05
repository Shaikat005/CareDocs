"""Streaming CSV extraction.

Comma, semicolon, and tab delimiters are accepted. Encoding falls back from
UTF-8 to Windows-1252, and that fallback is recorded. Rows are emitted in
bounded batches so a large file is not held as one string. Formula-like values
are preserved as text and are not executed.
"""

from __future__ import annotations

import csv
from collections.abc import Iterator
from pathlib import Path

from app.processing.contracts import ContentSegment, ExtractedTable, SourceReference
from app.processing.exceptions import MalformedCsv
from app.processing.limits import ProcessingLimits

_DELIMITERS = ",;\t"


def iter_csv_segments(path: Path, limits: ProcessingLimits) -> Iterator[ContentSegment]:
    encoding, warning = _decode_encoding(path)
    try:
        handle = path.open("r", encoding=encoding, newline="")
    except OSError as exc:
        raise MalformedCsv("The CSV file could not be read.") from exc
    with handle:
        sample = handle.read(8192)
        handle.seek(0)
        delimiter = _delimiter(sample)
        reader = csv.reader(handle, delimiter=delimiter)
        batch: list[list[str | None]] = []
        references: list[SourceReference] = []
        warnings = [warning] if warning else []
        formula_seen = False
        batch_index = 0
        row_number = 0
        header: list[str | None] | None = None
        try:
            for raw_row in reader:
                row_number += 1
                if row_number > limits.max_rows:
                    warnings.append(f"Rows after {limits.max_rows} were not read.")
                    break
                values = [cell if cell != "" else None for cell in raw_row]
                if any(isinstance(cell, str) and _formula_like(cell) for cell in values):
                    formula_seen = True
                if header is None and values:
                    header = values
                if header is not None and len(values) != len(header):
                    warnings.append(
                        f"Row {row_number} has {len(values)} fields instead of {len(header)}."
                    )
                batch.append(values)
                if len(references) < 2000:
                    for column, cell in enumerate(values, start=1):
                        if cell is not None:
                            references.append(
                                SourceReference(
                                    row_number=row_number,
                                    cell_address=f"C{column}",
                                    table_id=f"csv-{batch_index + 1}",
                                )
                            )
                if len(batch) >= limits.csv_batch_rows:
                    batch_index += 1
                    yield _batch(batch_index, batch, references, warnings, formula_seen, row_number)
                    batch = []
                    references = []
                    warnings = []
                    formula_seen = False
        except csv.Error as exc:
            raise MalformedCsv("The CSV file could not be parsed.") from exc
        if batch:
            batch_index += 1
            yield _batch(batch_index, batch, references, warnings, formula_seen, row_number)
        elif batch_index == 0:
            raise MalformedCsv("The CSV file has no records.")


def _batch(
    index: int,
    rows: list[list[str | None]],
    references: list[SourceReference],
    warnings: list[str],
    formula_seen: bool,
    last_row: int,
) -> ContentSegment:
    if formula_seen:
        warnings = [
            *warnings,
            "Formula-like values were preserved as text and were not executed.",
        ]
    start = last_row - len(rows) + 1
    lines = [" | ".join("" if cell is None else cell for cell in row) for row in rows]
    return ContentSegment(
        segment_key=f"csv:{index}",
        sequence=index,
        content_type="csv",
        row_start=start,
        row_end=last_row,
        extraction_method="csv",
        text="\n".join(lines),
        tables=[ExtractedTable(table_id=f"csv-{index}", rows=rows)],
        source_references=references,
        warnings=warnings,
    )


def _formula_like(value: str) -> bool:
    if value.startswith(("=", "@")):
        return True
    if len(value) < 2:
        return False
    return bool(value[0] in "+-" and not _numeric(value))


def _numeric(value: str) -> bool:
    body = value[1:] if value[0] in "+-" else value
    parts = body.split(".")
    return 1 <= len(parts) <= 2 and all(part.isdigit() for part in parts if part or len(parts) == 1)


def _decode_encoding(path: Path) -> tuple[str, str | None]:
    sample = path.read_bytes()[:8192]
    if sample.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig", None
    try:
        sample.decode("utf-8")
    except UnicodeDecodeError:
        return "cp1252", "The file was read as Windows-1252 because it is not valid UTF-8."
    return "utf-8", None


def _delimiter(sample: str) -> str:
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=_DELIMITERS)
    except csv.Error:
        return ","
    if dialect.delimiter not in _DELIMITERS:
        return ","
    return str(dialect.delimiter)
