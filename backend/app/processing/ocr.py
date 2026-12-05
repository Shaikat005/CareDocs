"""Tesseract OCR with word boxes and confidence.

Confidence values below zero are Tesseract's marker for non-word layout
records and are discarded. The remaining mean is a recognition score for the
page, not a probability that an invoice field is correct.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass

import pytesseract
from PIL import Image

from app.processing.exceptions import OcrFailure, OcrTimeout


@dataclass(frozen=True)
class OcrWord:
    text: str
    confidence: float
    x: int
    y: int
    width: int
    height: int


@dataclass(frozen=True)
class OcrResult:
    text: str
    words: list[OcrWord]
    mean_confidence: float | None


def recognize(
    image: Image.Image,
    *,
    language: str,
    timeout_seconds: int,
    page_segmentation_mode: int,
) -> OcrResult:
    config = f"--psm {page_segmentation_mode}"
    try:
        data = pytesseract.image_to_data(
            image,
            lang=language,
            config=config,
            output_type=pytesseract.Output.DICT,
            timeout=timeout_seconds,
        )
    except subprocess.TimeoutExpired as exc:
        raise OcrTimeout("OCR exceeded the configured time limit.") from exc
    except pytesseract.TesseractNotFoundError as exc:
        raise OcrFailure("Tesseract is not installed.") from exc
    except pytesseract.TesseractError as exc:
        message = str(exc).lower()
        if "timeout" in message or "timed out" in message:
            raise OcrTimeout("OCR exceeded the configured time limit.") from exc
        raise OcrFailure("OCR could not read this image.") from exc
    except RuntimeError as exc:
        if "timeout" in str(exc).lower():
            raise OcrTimeout("OCR exceeded the configured time limit.") from exc
        raise OcrFailure("OCR could not read this image.") from exc
    return normalize_tesseract_data(data)


def orientation_degrees(image: Image.Image, *, timeout_seconds: int) -> int | None:
    """Return 90, 180, or 270 when Tesseract OSD is confident. Otherwise None."""
    try:
        payload = pytesseract.image_to_osd(image, timeout=min(timeout_seconds, 15))
    except (pytesseract.TesseractError, RuntimeError, subprocess.TimeoutExpired):
        return None
    rotate = _osd_value(payload, "Rotate")
    confidence = _osd_value(payload, "Orientation confidence")
    if rotate not in {"90", "180", "270"}:
        return None
    if confidence is not None:
        try:
            if float(confidence) < 2:
                return None
        except ValueError:
            return None
    return int(rotate)


def text_quality(result: OcrResult) -> float:
    """Score readable words higher than a confident string of fragments.

    Mean Tesseract confidence is only a small part of the score. A page of
    one-character tokens can have a high mean and still be unusable.
    """
    if not result.words:
        return 0.0
    readable = 0
    fragments = 0
    for word in result.words:
        letters = sum(character.isalnum() for character in word.text)
        if len(word.text) >= 2 and letters / len(word.text) >= 0.75:
            readable += 1
        else:
            fragments += 1
    confidence = result.mean_confidence or 0
    # A low-confidence page can invent many long tokens. Do not let that outrank
    # a higher-confidence reading of the same image.
    word_weight = 0.25 if confidence < 40 else 1
    return readable * 2 * word_weight + confidence / 25 - fragments * 1.5


def readable(result: OcrResult) -> bool:
    return text_quality(result) >= 3


def correct_orientation(image: Image.Image, *, timeout_seconds: int) -> tuple[Image.Image, int]:
    """Apply Tesseract OSD. ``Rotate`` is the counter-clockwise correction."""
    degrees = orientation_degrees(image, timeout_seconds=timeout_seconds)
    if degrees is None:
        return image, 0
    return image.rotate(degrees, expand=True), degrees


def normalize_tesseract_data(data: dict[str, list[object]]) -> OcrResult:
    texts = data.get("text", [])
    confidences = data.get("conf", [])
    lefts = data.get("left", [])
    tops = data.get("top", [])
    widths = data.get("width", [])
    heights = data.get("height", [])
    words: list[OcrWord] = []
    scores: list[float] = []
    for index, raw_text in enumerate(texts):
        text = str(raw_text).strip()
        if not text:
            continue
        confidence = _confidence(confidences, index)
        if confidence is None:
            continue
        words.append(
            OcrWord(
                text=text,
                confidence=confidence,
                x=_integer(lefts, index),
                y=_integer(tops, index),
                width=_integer(widths, index),
                height=_integer(heights, index),
            )
        )
        scores.append(confidence)
    mean = sum(scores) / len(scores) if scores else None
    return OcrResult(text=" ".join(word.text for word in words), words=words, mean_confidence=mean)


def _confidence(values: list[object], index: int) -> float | None:
    if index >= len(values):
        return None
    try:
        confidence = float(str(values[index]))
    except ValueError:
        return None
    if confidence < 0:
        return None
    return confidence


def _integer(values: list[object], index: int) -> int:
    if index >= len(values):
        return 0
    try:
        return int(str(values[index]))
    except ValueError:
        return 0


def _osd_value(payload: str, label: str) -> str | None:
    prefix = f"{label}:"
    for line in payload.splitlines():
        if line.startswith(prefix):
            return line.split(":", 1)[1].strip()
    return None
