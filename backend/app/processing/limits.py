"""Resource bounds shared by the processors."""

from __future__ import annotations

from dataclasses import dataclass

from app.core.config import Settings


@dataclass(frozen=True)
class ProcessingLimits:
    max_pages: int
    max_frames: int
    max_sheets: int
    max_rows: int
    max_image_pixels: int
    max_zip_bytes: int
    max_zip_ratio: int
    csv_batch_rows: int
    ocr_language: str
    ocr_dpi: int
    ocr_timeout_seconds: int
    ocr_page_segmentation_mode: int
    min_native_chars: int

    @classmethod
    def from_settings(cls, settings: Settings) -> ProcessingLimits:
        return cls(
            max_pages=settings.processing_max_pages,
            max_frames=settings.processing_max_frames,
            max_sheets=settings.processing_max_sheets,
            max_rows=settings.processing_max_rows,
            max_image_pixels=settings.processing_max_image_pixels,
            max_zip_bytes=settings.processing_max_zip_bytes,
            max_zip_ratio=settings.processing_max_zip_ratio,
            csv_batch_rows=settings.processing_csv_batch_rows,
            ocr_language=settings.ocr_language,
            ocr_dpi=settings.ocr_dpi,
            ocr_timeout_seconds=settings.ocr_timeout_seconds,
            ocr_page_segmentation_mode=settings.ocr_page_segmentation_mode,
            min_native_chars=settings.ocr_min_native_chars,
        )
