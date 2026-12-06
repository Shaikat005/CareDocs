"""Render synthetic scanned invoices and score Tesseract inside the worker.

Labels are the strings drawn onto the images. They are not passed to Tesseract
except as pixels. Filenames do not contain the expected text.
"""

from __future__ import annotations

import json
import random
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent / "v1"
IMAGES = ROOT / "images"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def main() -> None:
    if IMAGES.exists():
        for path in IMAGES.iterdir():
            path.unlink()
    IMAGES.mkdir(parents=True, exist_ok=True)
    random.seed(20261207)
    specs = [
        ("SCAN_001.png", "clear", "INVOICE\nInvoice number: SCN-1001\nTotal: 42.00 USD\nCable 1 12.00 12.00", 28, None),
        ("SCAN_002.png", "clear", "INVOICE\nInvoice number: SCN-1002\nTotal: 18.50 USD\nVisit 1 18.50 18.50", 28, None),
        ("SCAN_003.png", "rotated", "INVOICE\nInvoice number: SCN-1003\nTotal: 75.00 USD", 28, "rotate"),
        ("SCAN_004.png", "blurry", "INVOICE\nInvoice number: SCN-1004\nTotal: 33.25 USD", 28, "blur"),
        ("SCAN_005.png", "noisy", "INVOICE\nInvoice number: SCN-1005\nTotal: 60.00 USD", 28, "noise"),
        ("SCAN_006.png", "low_contrast", "INVOICE\nInvoice number: SCN-1006\nTotal: 15.00 USD", 28, "contrast"),
        ("SCAN_007.png", "small_font", "INVOICE\nInvoice number: SCN-1007\nTotal: 9.99 USD", 12, None),
        ("SCAN_008.png", "clear", "INVOICE\nInvoice number: SCN-1008\nTotal: 120.00 USD\nPage 1 of 2", 28, None),
        ("SCAN_009.png", "clear", "Continued\nInvoice number: SCN-1008\nTotal: 120.00 USD\nLabor 2 40.00 80.00", 28, None),
    ]
    records = []
    for filename, kind, text, size, effect in specs:
        path = IMAGES / filename
        _draw(path, text, size, effect)
        records.append({"filename": filename, "kind": kind, "text": text})
    (ROOT / "ground_truth.json").write_text(json.dumps({"documents": records}, indent=2) + "\n", encoding="utf-8")
    subprocess.run(
        ["docker", "exec", "caredocs-worker-1", "mkdir", "-p", "/tmp/ocr-eval", "/tmp/ocr-out"],
        check=True,
    )
    subprocess.run(["docker", "cp", str(IMAGES) + "/.", "caredocs-worker-1:/tmp/ocr-eval"], check=True)
    for record in records:
        destination = f"/tmp/ocr-out/{Path(record['filename']).stem}"
        subprocess.run(
            [
                "docker", "exec", "caredocs-worker-1",
                "tesseract", f"/tmp/ocr-eval/{record['filename']}", destination,
                "--psm", "6",
            ],
            check=True,
            capture_output=True,
        )
    worker_dir = ROOT / "worker"
    if worker_dir.exists():
        for path in worker_dir.iterdir():
            path.unlink()
    subprocess.run(["docker", "cp", "caredocs-worker-1:/tmp/ocr-out/.", str(worker_dir)], check=True)
    scored = []
    character_errors = character_total = word_errors = word_total = 0
    identifier_hits = identifier_total = money_hits = money_total = 0
    for record in records:
        recognized = (ROOT / "worker" / f"{Path(record['filename']).stem}.txt").read_text(encoding="utf-8", errors="replace")
        expected = _norm(record["text"])
        observed = _norm(recognized)
        cer_distance = _distance(expected, observed)
        expected_words = expected.split()
        observed_words = observed.split()
        wer_distance = _distance(expected_words, observed_words)
        character_errors += cer_distance
        character_total += len(expected)
        word_errors += wer_distance
        word_total += len(expected_words)
        number = _field(record["text"], "Invoice number:")
        money = _field(record["text"], "Total:")
        if number:
            identifier_total += 1
            identifier_hits += int(number.casefold() in observed)
        if money:
            money_total += 1
            money_hits += int(money.split()[0] in observed)
        scored.append(
            {
                "filename": record["filename"],
                "kind": record["kind"],
                "cer": cer_distance / len(expected) if expected else None,
                "identifier_found": bool(number and number.casefold() in observed),
                "amount_found": bool(money and money.split()[0] in observed),
            }
        )
    summary = {
        "engine": "tesseract 5.3.0 inside caredocs-worker-1",
        "documents": len(records),
        "character_error_rate": character_errors / character_total,
        "word_error_rate": word_errors / word_total,
        "characters": character_total,
        "words": word_total,
        "identifier_accuracy": identifier_hits / identifier_total,
        "identifier_support": [identifier_hits, identifier_total],
        "amount_accuracy": money_hits / money_total,
        "amount_support": [money_hits, money_total],
        "normalization": "casefold and collapsed whitespace",
        "files": scored,
        "invoice_extraction": "not measured here; this file is OCR text only",
    }
    (ROOT / "ocr_score.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: summary[key] for key in ("documents", "character_error_rate", "word_error_rate", "identifier_accuracy", "amount_accuracy")}, indent=2))


def _draw(path: Path, text: str, size: int, effect: str | None) -> None:
    font = ImageFont.truetype(FONT, size)
    image = Image.new("RGB", (900, 500), "white")
    draw = ImageDraw.Draw(image)
    draw.multiline_text((40, 40), text, fill="black", font=font, spacing=8)
    if effect == "rotate":
        image = image.rotate(90, expand=True, fillcolor="white")
    elif effect == "blur":
        image = image.filter(ImageFilter.GaussianBlur(radius=1.6))
    elif effect == "noise":
        pixels = image.load()
        assert pixels is not None
        for _ in range(8000):
            x = random.randrange(image.width)
            y = random.randrange(image.height)
            pixels[x, y] = (random.randrange(255),) * 3
    elif effect == "contrast":
        image = ImageEnhance.Contrast(image).enhance(0.35)
    image.save(path)


def _norm(text: str) -> str:
    return " ".join(text.casefold().split())


def _field(text: str, label: str) -> str | None:
    for line in text.splitlines():
        if line.startswith(label):
            return line.split(":", 1)[1].strip()
    return None


def _distance(left: str | list[str], right: str | list[str]) -> int:
    previous = list(range(len(right) + 1))
    for index, item in enumerate(left, start=1):
        current = [index]
        for other_index, other in enumerate(right, start=1):
            cost = 0 if item == other else 1
            current.append(min(current[-1] + 1, previous[other_index] + 1, previous[other_index - 1] + cost))
        previous = current
    return previous[-1]


if __name__ == "__main__":
    main()
