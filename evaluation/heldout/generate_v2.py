"""Independent evaluation set v2.

Labels are written before rendering. The extraction model is not used.
Template wording differs from held-out v1. Filenames do not contain answers.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from fpdf import FPDF

SEED = 20261207
VERSION = "heldout-v2-2026-12-06"
ROOT = Path(__file__).resolve().parent / "v2"
DOCUMENTS = ROOT / "documents"
SUPPLIERS = ("Kepler Supply", "Orion Freight", "Pallet & Co", "Nimbus Parts")
CUSTOMERS = ("West Dock", "Lumen Clinic", "Field School", "Brick Market")


def main() -> None:
    if DOCUMENTS.exists():
        for path in DOCUMENTS.iterdir():
            path.unlink()
    DOCUMENTS.mkdir(parents=True, exist_ok=True)
    records = []
    index = 1

    def add(name: str, category: str, text: str | bytes, invoices: list[dict[str, object]], **extra: object) -> None:
        nonlocal index
        data = text.encode() if isinstance(text, str) else text
        path = DOCUMENTS / name
        path.write_bytes(data)
        records.append(
            {
                "id": f"V2_{index:03d}",
                "filename": name,
                "category": category,
                "sha256": hashlib.sha256(data).hexdigest(),
                "byte_size": len(data),
                "invoices": invoices,
                "document_type": extra.get("document_type", "invoice" if invoices else "non_invoice"),
                **extra,
            }
        )
        index += 1

    for offset in range(8):
        invoice = _invoice(offset)
        add(f"V2_{index:03d}.pdf", "unfamiliar_invoice", _pdf(_body(invoice)), [invoice])
    for offset in range(3):
        invoice = _invoice(20 + offset, lines=4)
        first, second = _body(invoice).split("ITEMS\n", 1)
        add(
            f"V2_{index:03d}.pdf",
            "unfamiliar_multipage",
            _pdf_pages([first + "Continued on the following page", f"Account: {invoice['invoice_number']}\n" + second]),
            [invoice],
        )
    narratives = [
        (
            "Kepler Supply asks West Dock to settle 88.00 USD for two crates. The account code is K-440 and the date is 2026-02-11.",
            {"invoice_number": "K-440", "supplier_name": "Kepler Supply", "customer_name": "West Dock", "total": "88.00", "currency": "USD", "invoice_date": "2026-02-11"},
        ),
        (
            "Orion Freight billed Lumen Clinic 64.50 EUR on 2026-03-09 for one delivery, account R-12.",
            {"invoice_number": "R-12", "supplier_name": "Orion Freight", "customer_name": "Lumen Clinic", "total": "64.50", "currency": "EUR", "invoice_date": "2026-03-09"},
        ),
    ]
    for text, invoice in narratives:
        add(f"V2_{index:03d}.pdf", "narrative_invoice", _pdf(text), [invoice])
    add(f"V2_{index:03d}.pdf", "non_invoice", _pdf("Shift notes for the loading bay. No charges are listed."), [], document_type="non_invoice")
    add(
        f"V2_{index:03d}.pdf",
        "corrupted_pdf",
        b"%PDF-1.4\nincomplete",
        [],
        document_type="rejected",
        expected_failure="corrupted_document",
    )
    manifest = {
        "version": VERSION,
        "seed": SEED,
        "methodology": "Labels were written in generate_v2.py before rendering. Wording is not the v1 template.",
        "document_count": len(records),
        "documents": records,
    }
    (ROOT / "ground_truth.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {len(records)} documents")


def _invoice(offset: int, lines: int = 2) -> dict[str, object]:
    quantity = 1 + offset % 2
    price = 8 + offset
    items = []
    subtotal = 0
    for line_index in range(lines):
        amount = quantity * (price + line_index)
        subtotal += amount
        items.append(
            {
                "description": f"Crate {line_index + 1}",
                "quantity": str(quantity),
                "unit_price": f"{price + line_index}.00",
                "line_amount": f"{amount}.00",
            }
        )
    return {
        "invoice_number": f"K{offset:03d}",
        "invoice_date": f"2026-{(offset % 9) + 1:02d}-04",
        "supplier_name": SUPPLIERS[offset % len(SUPPLIERS)],
        "customer_name": CUSTOMERS[offset % len(CUSTOMERS)],
        "subtotal": f"{subtotal}.00",
        "tax": None,
        "total": f"{subtotal}.00",
        "currency": "USD" if offset % 2 == 0 else "EUR",
        "line_items": items,
    }


def _body(invoice: dict[str, object]) -> str:
    rows = [
        f"{line['description']} {line['quantity']} {line['unit_price']} {line['line_amount']}"
        for line in invoice["line_items"]
    ]
    return "\n".join(
        [
            "COMMERCIAL BILL",
            f"Account: {invoice['invoice_number']}",
            f"Issued: {invoice['invoice_date']}",
            f"From: {invoice['supplier_name']}",
            f"To: {invoice['customer_name']}",
            f"Money: {invoice['currency']}",
            "Item Qty Rate Value",
            "ITEMS",
            *rows,
            f"Amount payable: {invoice['total']}",
        ]
    )


def _pdf(text: str) -> bytes:
    return _pdf_pages([text])


def _pdf_pages(pages: list[str]) -> bytes:
    pdf = FPDF()
    pdf.set_font("Helvetica", size=11)
    for page in pages:
        pdf.add_page()
        pdf.multi_cell(0, 6, page)
    return bytes(pdf.output())


if __name__ == "__main__":
    main()
