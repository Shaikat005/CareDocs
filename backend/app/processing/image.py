"""JPEG, PNG, and multi-frame TIFF processing.

Frames are decoded one at a time. A low-confidence baseline OCR pass can be
retried with the enhanced preprocessing strategy. The better of the two
results is kept.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from PIL import Image

from app.processing.contracts import BoundingBox, ContentSegment, SourceReference
from app.processing.exceptions import ResourceLimitExceeded
from app.processing.limits import ProcessingLimits
from app.processing.ocr import OcrResult, readable, recognize, text_quality
from app.processing.preprocessing import open_image, prepare_for_ocr


def iter_image_segments(path: Path, limits: ProcessingLimits) -> Iterator[ContentSegment]:
    image = open_image(str(path), max_pixels=limits.max_image_pixels)
    try:
        frames = int(getattr(image, "n_frames", 1))
        if frames > limits.max_frames:
            raise ResourceLimitExceeded(
                f"The image has {frames} frames, above the limit of {limits.max_frames}."
            )
        for number in range(1, frames + 1):
            try:
                image.seek(number - 1)
                frame = image.copy()
            except (EOFError, OSError):
                yield _failed_frame(number, "This image frame could not be decoded.")
                break
            try:
                segment = _recognize_frame(frame, number, limits)
                segment.total_units = frames
                yield segment
            finally:
                frame.close()
    finally:
        image.close()


def _best_orientation(
    frame: Image.Image, limits: ProcessingLimits
) -> tuple[Image.Image, int, OcrResult, str]:
    winner: tuple[Image.Image, int, OcrResult, str, float] | None = None
    for degrees in (0, 90, 180, 270):
        candidate = frame if degrees == 0 else frame.rotate(degrees, expand=True)
        prepared, strategy = prepare_for_ocr(
            candidate, "baseline", max_pixels=limits.max_image_pixels
        )
        result = recognize(
            prepared,
            language=limits.ocr_language,
            timeout_seconds=limits.ocr_timeout_seconds,
            page_segmentation_mode=limits.ocr_page_segmentation_mode,
        )
        score = text_quality(result)
        if winner is None or score > winner[4]:
            winner = (candidate, degrees, result, strategy, score)
    assert winner is not None
    image, degrees, result, strategy, score = winner
    if score < 3:
        enhanced_image, enhanced_strategy = prepare_for_ocr(
            image, "enhanced", max_pixels=limits.max_image_pixels
        )
        enhanced = recognize(
            enhanced_image,
            language=limits.ocr_language,
            timeout_seconds=limits.ocr_timeout_seconds,
            page_segmentation_mode=limits.ocr_page_segmentation_mode,
        )
        if text_quality(enhanced) > score:
            return image, degrees, enhanced, enhanced_strategy
    return image, degrees, result, strategy


def _recognize_frame(frame: Image.Image, number: int, limits: ProcessingLimits) -> ContentSegment:
    _oriented, degrees, result, strategy = _best_orientation(frame, limits)
    warnings: list[str] = []
    if degrees:
        warnings.append(
            f"The image was rotated {degrees} degrees before OCR. "
            "Word boxes use that corrected image."
        )
    if not readable(result):
        warnings.append(
            "OCR output looks unusable. It was kept for inspection and this frame needs review."
        )
    elif result.mean_confidence is not None and result.mean_confidence < 45:
        warnings.append("OCR confidence is low and is not a probability that a field is correct.")
    uncertain = [
        word.text
        for word in result.words
        if any(character.isdigit() for character in word.text)
        and len(word.text) >= 4
        and word.confidence < 80
    ]
    if uncertain:
        warnings.append(
            "An identifier or amount was recognized with low OCR confidence "
            "and was not corrected automatically."
        )
    if not result.text.strip():
        warnings.append("OCR did not recognize text in this frame.")
    references = [
        SourceReference(
            frame_number=number,
            bounding_box=BoundingBox(
                coordinate_space="image_pixels_top_left",
                x0=float(word.x),
                y0=float(word.y),
                x1=float(word.x + word.width),
                y1=float(word.y + word.height),
            ),
        )
        for word in result.words[:400]
    ]
    return ContentSegment(
        segment_key=f"frame:{number}",
        sequence=number,
        content_type="frame",
        frame_number=number,
        extraction_method="ocr",
        text=result.text,
        source_references=references,
        ocr_mean_confidence=result.mean_confidence,
        warnings=warnings,
        preprocessing=strategy,
    )


def _failed_frame(number: int, message: str) -> ContentSegment:
    return ContentSegment(
        segment_key=f"frame:{number}",
        sequence=number,
        content_type="frame",
        frame_number=number,
        extraction_method="ocr",
        warnings=[message],
        failed=True,
    )
