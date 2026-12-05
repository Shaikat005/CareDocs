"""Versioned internal representation shared by every file processor.

Coordinates are explicit:

- ``pdfplumber_top_left``: origin at the top-left of the PDF page, units in
  PDF points. ``y`` increases downward. This matches pdfplumber's ``top`` and
  ``bottom`` values.
- ``image_pixels_top_left``: origin at the top-left of the image that was
  passed to Tesseract, in pixels. If preprocessing resized or rotated that
  image, the box refers to the preprocessed image, not the original file.
  ``preprocessing`` names the strategy that produced that image.

Bounding boxes and confidence values are omitted when the extractor does not
provide them. OCR confidence is a Tesseract word score, not a calibrated
probability that a financial field is correct.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

SCHEMA_VERSION = "1.0"
PROCESSOR_VERSION = "parse-1.0"

CoordinateSpace = Literal["pdfplumber_top_left", "image_pixels_top_left"]
ExtractionMethod = Literal["native_pdf", "ocr", "hybrid", "spreadsheet", "csv"]
ContentKind = Literal["page", "frame", "sheet", "csv"]


class BoundingBox(BaseModel):
    coordinate_space: CoordinateSpace
    x0: float
    y0: float
    x1: float
    y1: float


class SourceReference(BaseModel):
    page_number: int | None = None
    frame_number: int | None = None
    sheet_name: str | None = None
    row_number: int | None = None
    cell_address: str | None = None
    table_id: str | None = None
    text_start: int | None = None
    text_end: int | None = None
    bounding_box: BoundingBox | None = None


class ExtractedTable(BaseModel):
    table_id: str
    rows: list[list[str | None]] = Field(default_factory=list)


class ContentSegment(BaseModel):
    segment_key: str
    sequence: int
    content_type: ContentKind
    page_number: int | None = None
    frame_number: int | None = None
    sheet_name: str | None = None
    row_start: int | None = None
    row_end: int | None = None
    extraction_method: ExtractionMethod
    text: str = ""
    tables: list[ExtractedTable] = Field(default_factory=list)
    source_references: list[SourceReference] = Field(default_factory=list)
    ocr_mean_confidence: float | None = None
    warnings: list[str] = Field(default_factory=list)
    preprocessing: str | None = None
    failed: bool = False
    total_units: int | None = None


class ParseOutcome(BaseModel):
    """Summary returned after a processor finishes yielding segments."""

    page_count: int | None = None
    sheet_count: int | None = None
    row_count: int | None = None
    warnings: list[str] = Field(default_factory=list)
