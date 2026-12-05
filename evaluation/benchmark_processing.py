"""Measure document parsing on synthetic files.

Run from the backend environment:

    cd backend
    uv run python ../evaluation/benchmark_processing.py

The script prints one JSON object. It does not call a hosted model.
Scanned-page OCR is recorded as blocked when the tesseract executable is absent.
"""

from __future__ import annotations

import json
import os
import platform
import resource
import shutil
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))

from app.processing.csv_processor import iter_csv_segments  # noqa: E402
from app.processing.detector import FileKind  # noqa: E402
from app.processing.limits import ProcessingLimits  # noqa: E402
from app.processing.pipeline import iter_segments  # noqa: E402
from app.processing.spreadsheet import iter_xlsx_segments  # noqa: E402
from tests.fixtures.pdfgen import build_text_pdf  # noqa: E402


def limits() -> ProcessingLimits:
    return ProcessingLimits(
        max_pages=2000,
        max_frames=20,
        max_sheets=10,
        max_rows=20000,
        max_image_pixels=5_000_000,
        max_zip_bytes=20_000_000,
        max_zip_ratio=50,
        csv_batch_rows=500,
        ocr_language="eng",
        ocr_dpi=150,
        ocr_timeout_seconds=20,
        ocr_page_segmentation_mode=6,
        min_native_chars=10,
    )


def rss_kb() -> int:
    return int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


def consume(path: Path, kind: FileKind) -> tuple[int, int, float, int]:
    started = time.perf_counter()
    before = rss_kb()
    pages = 0
    characters = 0
    for segment in iter_segments(path, kind, limits()):
        pages += 1
        characters += len(segment.text)
    elapsed = time.perf_counter() - started
    return pages, characters, elapsed, max(rss_kb() - before, 0)


def parse_pdf_worker(path: str) -> int:
    count = 0
    for _segment in iter_segments(Path(path), FileKind.PDF, limits()):
        count += 1
    return count


def digital_case(directory: Path, pages: int) -> dict[str, object]:
    path = directory / f"digital-{pages}.pdf"
    lines = [f"Invoice INV-{index:05d} Total {index}.00" for index in range(1, pages + 1)]
    path.write_bytes(build_text_pdf(lines))
    count, characters, elapsed, rss_delta = consume(path, FileKind.PDF)
    per_minute = (count / elapsed * 60) if elapsed else 0
    return {
        "kind": "digital_pdf",
        "pages": pages,
        "segments": count,
        "characters": characters,
        "seconds": round(elapsed, 3),
        "pages_per_minute": round(per_minute, 1),
        "rss_delta_kb": rss_delta,
        "file_bytes": path.stat().st_size,
    }


def spreadsheet_case(directory: Path) -> dict[str, object]:
    from openpyxl import Workbook

    path = directory / "books.xlsx"
    workbook = Workbook()
    first = workbook.active
    assert first is not None
    first.title = "January"
    first.append(["invoice", "amount"])
    for index in range(1, 201):
        first.append([f"INV-{index:04d}", index])
    second = workbook.create_sheet("February")
    second.append(["invoice", "amount"])
    second.append(["INV-0201", 201])
    workbook.save(path)
    started = time.perf_counter()
    segments = list(iter_xlsx_segments(path, limits()))
    elapsed = time.perf_counter() - started
    return {
        "kind": "xlsx",
        "sheets": len(segments),
        "seconds": round(elapsed, 3),
        "file_bytes": path.stat().st_size,
    }


def csv_case(directory: Path) -> dict[str, object]:
    path = directory / "rows.csv"
    lines = ["invoice,amount"] + [f"INV-{index:05d},{index}.00" for index in range(1, 2001)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    started = time.perf_counter()
    batches = list(iter_csv_segments(path, limits()))
    elapsed = time.perf_counter() - started
    rows = sum((segment.row_end or 0) - (segment.row_start or 0) + 1 for segment in batches)
    return {
        "kind": "csv",
        "batches": len(batches),
        "rows": rows,
        "seconds": round(elapsed, 3),
        "file_bytes": path.stat().st_size,
    }


def concurrency_case(directory: Path) -> dict[str, object]:
    paths: list[str] = []
    for index in range(4):
        path = directory / f"concurrent-{index}.pdf"
        path.write_bytes(
            build_text_pdf([f"Invoice INV-{index}-{page}" for page in range(1, 26)])
        )
        paths.append(str(path))
    started = time.perf_counter()
    with ProcessPoolExecutor(max_workers=2) as pool:
        counts = list(pool.map(parse_pdf_worker, paths))
    elapsed = time.perf_counter() - started
    children = int(resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)
    return {
        "kind": "concurrent_digital_pdf",
        "workers": 2,
        "documents": 4,
        "pages_each": 25,
        "segments": sum(counts),
        "seconds": round(elapsed, 3),
        "children_max_rss_kb": children,
    }


def main() -> None:
    hardware = {
        "system": platform.system(),
        "machine": platform.machine(),
        "processor": platform.processor(),
        "cpu_count": os.cpu_count(),
        "python": platform.python_version(),
    }
    with tempfile.TemporaryDirectory(prefix="caredocs-bench-") as raw:
        directory = Path(raw)
        cases = [
            digital_case(directory, 1),
            digital_case(directory, 100),
            digital_case(directory, 1000),
            spreadsheet_case(directory),
            csv_case(directory),
            concurrency_case(directory),
        ]
    tesseract = shutil.which("tesseract")
    payload = {
        "hardware": hardware,
        "tesseract": tesseract,
        "cases": cases,
        "ocr": {
            "status": "not_run",
            "reason": "tesseract executable was not found on this host"
            if tesseract is None
            else "host OCR was not part of this script run",
        },
        "scanned_1000_page": {
            "status": "unverified",
            "reason": "A 1,000-page scanned benchmark was not executed.",
        },
        "peak_self_rss_kb": rss_kb(),
    }
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
