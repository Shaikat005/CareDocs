"""Decide whether a PDF page should use native text or OCR.

A page with a short text layer over a large image is routed to OCR. The thin
text layer is not merged, because combining the two sources can duplicate or
reorder the same words. The warning is stored on the segment instead.
"""

from __future__ import annotations


def route_pdf_page(*, text: str, image_area_ratio: float, min_chars: int) -> tuple[str, list[str]]:
    cleaned = text.strip()
    if not cleaned:
        if image_area_ratio >= 0.15:
            return "ocr", []
        return "native_pdf", []
    alphanumeric = sum(character.isalnum() for character in cleaned)
    quality = alphanumeric / len(cleaned)
    if quality < 0.4 or "\ufffd" in cleaned:
        return "ocr", []
    if image_area_ratio >= 0.85 and len(cleaned) < min_chars * 3:
        return (
            "hybrid",
            [
                "This page has a thin text layer over a large image. "
                "OCR is compared with the native text and is not concatenated."
            ],
        )
    if len(cleaned) < min_chars and image_area_ratio >= 0.35:
        return "ocr", []
    return "native_pdf", []
