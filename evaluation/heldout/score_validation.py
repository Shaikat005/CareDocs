"""Score the validation engine on ground-truth records, not on extracted records."""

from __future__ import annotations

import json
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.extraction.contracts import InvoiceDraft, LineItemDraft
from app.validation.engine import validate_invoice

DATASET = Path(__file__).resolve().parent / "v1"


def main() -> None:
    truth = json.loads((DATASET / "ground_truth.json").read_text(encoding="utf-8"))
    true_positive = false_positive = false_negative = 0
    checked = 0
    for document in truth["documents"]:
        for invoice in document["invoices"]:
            if not invoice.get("line_items") or invoice.get("tax") is None or invoice.get("subtotal") is None:
                continue
            draft = _draft(invoice, document.get("document_type", "invoice"))
            checked += 1
            clean = [item.rule_id for item in validate_invoice(draft, duplicate=False)]
            if "VAL-007" in clean:
                false_positive += 1
            broken = _draft(invoice, document.get("document_type", "invoice"))
            broken.total = (broken.total or Decimal("0")) + Decimal("1.00")
            flagged = [item.rule_id for item in validate_invoice(broken, duplicate=False)]
            if "VAL-007" in flagged:
                true_positive += 1
            else:
                false_negative += 1
    precision = true_positive / (true_positive + false_positive) if true_positive + false_positive else None
    recall = true_positive / (true_positive + false_negative) if true_positive + false_negative else None
    f1 = None
    if precision and recall:
        f1 = 2 * precision * recall / (precision + recall)
    result = {
        "unit": "ground-truth invoice with a changed total",
        "records": checked,
        "true_positive": true_positive,
        "false_positive": false_positive,
        "false_negative": false_negative,
        "precision": precision,
        "recall": recall,
        "f1": f1,
    }
    (DATASET / "validation_score.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


def _draft(invoice: dict[str, object], document_type: object) -> InvoiceDraft:
    kind = document_type if document_type in {"invoice", "receipt", "credit_note"} else "invoice"
    return InvoiceDraft(
        document_type=kind,
        invoice_number=invoice.get("invoice_number"),
        invoice_date=_date(invoice.get("invoice_date")),
        supplier_name=invoice.get("supplier_name"),
        customer_name=invoice.get("customer_name"),
        subtotal=_money(invoice.get("subtotal")),
        tax=_money(invoice.get("tax")),
        total=_money(invoice.get("total")),
        currency=invoice.get("currency"),
        line_items=[
            LineItemDraft(
                description=str(line["description"]),
                quantity=_money(line["quantity"]),
                unit_price=_money(line["unit_price"]),
                line_amount=_money(line["line_amount"]),
            )
            for line in invoice.get("line_items") or []
        ],
    )


def _money(value: object) -> Decimal | None:
    if value is None:
        return None
    return Decimal(str(value))


def _date(value: object) -> date | None:
    if not value:
        return None
    year, month, day = str(value).split("-")
    return date(int(year), int(month), int(day))


if __name__ == "__main__":
    main()
