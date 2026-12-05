"""Select a processor and yield segments one at a time."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from app.processing.contracts import ContentSegment
from app.processing.csv_processor import iter_csv_segments
from app.processing.detector import FileKind
from app.processing.image import iter_image_segments
from app.processing.limits import ProcessingLimits
from app.processing.pdf import iter_pdf_segments
from app.processing.spreadsheet import iter_xls_segments, iter_xlsx_segments


def iter_segments(path: Path, kind: FileKind, limits: ProcessingLimits) -> Iterator[ContentSegment]:
    if kind is FileKind.PDF:
        yield from iter_pdf_segments(path, limits)
    elif kind in {FileKind.JPEG, FileKind.PNG, FileKind.TIFF}:
        yield from iter_image_segments(path, limits)
    elif kind is FileKind.XLSX:
        yield from iter_xlsx_segments(path, limits)
    elif kind is FileKind.XLS:
        yield from iter_xls_segments(path, limits)
    elif kind is FileKind.CSV:
        yield from iter_csv_segments(path, limits)
    else:
        raise AssertionError(f"Unhandled file kind: {kind}")
