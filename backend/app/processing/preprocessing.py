"""Image preparation for OCR.

The original file is never modified. Operations are grouped into two
strategies. Baseline keeps grayscale pixels so decimal points and fine table
lines survive. Enhanced denoise and contrast are used only as a retry when
baseline OCR looks weak. Adaptive thresholding is applied only when the
grayscale image has very low contrast.
"""

from __future__ import annotations

from typing import Literal

import cv2
import numpy as np
from PIL import Image, ImageOps

from app.processing.exceptions import ImageDecodeFailure, ResourceLimitExceeded

Strategy = Literal["baseline", "enhanced"]
_MAX_EDGE = 3000


def open_image(path: str, *, max_pixels: int) -> Image.Image:
    Image.MAX_IMAGE_PIXELS = max_pixels
    try:
        image = Image.open(path)
        image.load()
    except Image.DecompressionBombError as exc:
        raise ResourceLimitExceeded("The image exceeds the configured pixel limit.") from exc
    except OSError as exc:
        raise ImageDecodeFailure("The image could not be decoded.") from exc
    return image


def prepare_for_ocr(
    image: Image.Image, strategy: Strategy, *, max_pixels: int
) -> tuple[Image.Image, str]:
    if image.width * image.height > max_pixels:
        raise ResourceLimitExceeded("The image exceeds the configured pixel limit.")
    oriented = ImageOps.exif_transpose(image) or image
    flattened = _flatten(oriented)
    resized = _resize(flattened)
    if strategy == "baseline":
        return resized.convert("L"), "exif-orientation,flatten,grayscale,resize"
    gray = np.asarray(resized.convert("L"))
    denoised = cv2.fastNlMeansDenoising(gray, h=10)
    contrasted = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(denoised)
    deskewed = deskew(contrasted)
    steps = "exif-orientation,flatten,denoise,contrast,deskew,resize"
    if float(deskewed.std()) < 28:
        deskewed = cv2.adaptiveThreshold(
            deskewed,
            255,
            cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY,
            31,
            8,
        )
        steps += ",adaptive-threshold"
    return Image.fromarray(deskewed), steps


def rotate_right_angles(image: Image.Image, degrees: int) -> Image.Image:
    """Rotate by 90, 180, or 270 degrees clockwise. Other values are ignored."""
    normalized = degrees % 360
    if normalized == 90:
        return image.transpose(Image.Transpose.ROTATE_270)
    if normalized == 180:
        return image.transpose(Image.Transpose.ROTATE_180)
    if normalized == 270:
        return image.transpose(Image.Transpose.ROTATE_90)
    return image


def deskew(gray: np.ndarray) -> np.ndarray:
    """Straighten a small skew. Large angles are left for orientation detection."""
    coords = np.column_stack(np.where(gray < 200))
    if coords.shape[0] < 80:
        return gray
    angle = float(cv2.minAreaRect(coords)[-1])
    if angle < -45:
        angle = 90 + angle
    elif angle > 45:
        angle = angle - 90
    if abs(angle) < 0.4 or abs(angle) > 15:
        return gray
    height, width = gray.shape[:2]
    matrix = cv2.getRotationMatrix2D((width / 2, height / 2), angle, 1.0)
    return cv2.warpAffine(
        gray,
        matrix,
        (width, height),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE,
    )


def _flatten(image: Image.Image) -> Image.Image:
    if image.mode == "RGBA":
        background = Image.new("RGB", image.size, (255, 255, 255))
        background.paste(image, mask=image.getchannel("A"))
        return background
    if image.mode == "P" and "transparency" in image.info:
        return _flatten(image.convert("RGBA"))
    if image.mode != "RGB":
        return image.convert("RGB")
    return image


def _resize(image: Image.Image) -> Image.Image:
    edge = max(image.size)
    if edge <= _MAX_EDGE:
        return image
    scale = _MAX_EDGE / edge
    resized = image.resize((max(1, int(image.width * scale)), max(1, int(image.height * scale))))
    return resized
