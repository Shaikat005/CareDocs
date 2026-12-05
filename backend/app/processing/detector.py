"""Identify a file from its name and its leading bytes.

The extension is a hint. Container formats are opened far enough to confirm
the format. CSV has no signature, so it is accepted only when the extension
says CSV and the bytes are text.
"""

from __future__ import annotations

import zipfile
from enum import StrEnum
from pathlib import Path

from app.processing.exceptions import (
    CorruptedDocument,
    EmptyDocument,
    OversizedDocument,
    ResourceLimitExceeded,
    SignatureMismatch,
    SpreadsheetParserFailure,
    UnsupportedDocument,
)

_EXTENSIONS = {
    ".pdf": "pdf",
    ".jpg": "jpeg",
    ".jpeg": "jpeg",
    ".png": "png",
    ".tif": "tiff",
    ".tiff": "tiff",
    ".xlsx": "xlsx",
    ".xls": "xls",
    ".csv": "csv",
}


class FileKind(StrEnum):
    PDF = "pdf"
    JPEG = "jpeg"
    PNG = "png"
    TIFF = "tiff"
    XLSX = "xlsx"
    XLS = "xls"
    CSV = "csv"


def detect_file(
    path: Path,
    original_filename: str,
    *,
    byte_size: int,
    max_bytes: int,
    max_zip_bytes: int = 500_000_000,
    max_zip_ratio: int = 80,
) -> FileKind:
    if byte_size > max_bytes:
        raise OversizedDocument("The file exceeds the configured upload limit.")
    if byte_size <= 0:
        raise EmptyDocument("The file is empty.")
    extension = Path(original_filename).suffix.lower()
    hinted = _EXTENSIONS.get(extension)
    if hinted is None:
        raise UnsupportedDocument("This file type is not supported.")
    header = path.read_bytes()[:16]
    if hinted == "csv":
        _require_text(path)
        return FileKind.CSV
    detected = _signature(header)
    if detected is None or detected != hinted:
        raise SignatureMismatch("The file contents do not match its extension.")
    if hinted == "xlsx":
        _require_xlsx(path, max_uncompressed=max_zip_bytes, max_ratio=max_zip_ratio)
    return FileKind(hinted)


def _signature(header: bytes) -> str | None:
    if header.startswith(b"%PDF"):
        return "pdf"
    if header.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if header.startswith(b"II*\x00") or header.startswith(b"MM\x00*"):
        return "tiff"
    if header.startswith(b"PK\x03\x04"):
        return "xlsx"
    if header.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        return "xls"
    return None


def _require_text(path: Path) -> None:
    sample = path.read_bytes()[:8192]
    if b"\x00" in sample:
        raise SignatureMismatch("The CSV file contains binary data.")
    for encoding in ("utf-8-sig", "utf-8", "cp1252"):
        try:
            sample.decode(encoding)
            return
        except UnicodeDecodeError:
            continue
    raise CorruptedDocument("The CSV file is not valid UTF-8 or Windows-1252 text.")


def _require_xlsx(path: Path, *, max_uncompressed: int = 500_000_000, max_ratio: int = 80) -> None:
    try:
        archive = zipfile.ZipFile(path)
    except zipfile.BadZipFile as exc:
        raise CorruptedDocument("The spreadsheet archive is malformed.") from exc
    with archive:
        names = set(archive.namelist())
        if "[Content_Types].xml" not in names or "xl/workbook.xml" not in names:
            raise SignatureMismatch("The file is a ZIP archive but not an Excel workbook.")
        uncompressed = 0
        compressed = 0
        for info in archive.infolist():
            uncompressed += info.file_size
            compressed += max(info.compress_size, 1)
            if uncompressed > max_uncompressed:
                raise ResourceLimitExceeded("The spreadsheet expands beyond the configured limit.")
        if compressed and uncompressed / compressed > max_ratio:
            raise SpreadsheetParserFailure("The spreadsheet compression ratio is not allowed.")
