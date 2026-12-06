"""Score deterministic extraction against the frozen held-out labels.

This script does not call an external model. It uses the local parser and the
labeled extractor only.
"""

from __future__ import annotations

import json
import math
import os
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.processing.exceptions import ProcessingError
from tests.unit.test_manual_qa import _invoices

DATASET = Path(os.environ["DATASET_DIR"]) if os.environ.get("DATASET_DIR") else Path(__file__).resolve().parent / "v1"
FIELDS = (
    "invoice_number",
    "invoice_date",
    "supplier_name",
    "customer_name",
    "subtotal",
    "tax",
    "total",
    "currency",
)


def main() -> None:
    truth = json.loads((DATASET / "ground_truth.json").read_text(encoding="utf-8"))
    field_hits = {"present": [0, 0], "missing": [0, 0], "all": [0, 0]}
    by_category: dict[str, list[int]] = {}
    records_correct = 0
    records_scored = 0
    line_tp = line_fp = line_fn = 0
    description_hits = quantity_hits = price_hits = amount_hits = 0
    line_compared = 0
    rejected_expected = rejected_correct = 0
    valid_attempted = valid_parsed = 0
    misses = extras = 0
    errors: list[dict[str, object]] = []

    for document in truth["documents"]:
        category = str(document["category"])
        path = DATASET / "documents" / str(document["filename"])
        if document.get("expected_failure"):
            rejected_expected += 1
            try:
                _invoices(path)
            except ProcessingError:
                rejected_correct += 1
            else:
                errors.append({"id": document["id"], "error": "invalid file was accepted"})
            continue
        valid_attempted += 1
        try:
            predicted = _invoices(path)
        except ProcessingError as exc:
            errors.append({"id": document["id"], "error": type(exc).__name__})
            continue
        valid_parsed += 1
        expected = list(document["invoices"])
        pairs, missed_invoices, extra = _assign(expected, predicted)
        misses += len(missed_invoices)
        extras += extra
        if document.get("document_type") == "non_invoice":
            records_scored += 1
            if not predicted and not missed_invoices:
                records_correct += 1
            else:
                errors.append({"id": document["id"], "error": "non-invoice produced a financial record"})
            continue
        for expected_invoice, draft in pairs:
            records_scored += 1
            record_ok = True
            for field in FIELDS:
                if field not in expected_invoice:
                    continue
                expected_value = expected_invoice.get(field)
                observed = _field(draft, field)
                kind = "missing" if expected_value is None else "present"
                field_hits[kind][1] += 1
                field_hits["all"][1] += 1
                by_category.setdefault(category, [0, 0])
                by_category[category][1] += 1
                if _same(expected_value, observed):
                    field_hits[kind][0] += 1
                    field_hits["all"][0] += 1
                    by_category[category][0] += 1
                else:
                    record_ok = False
                    if len(errors) < 25:
                        errors.append(
                            {
                                "id": document["id"],
                                "field": field,
                                "expected": expected_value,
                                "observed": observed,
                            }
                        )
            expected_lines = list(expected_invoice.get("line_items") or [])
            if expected_lines:
                tp, fp, fn, detail = _lines(expected_lines, draft.line_items or [])
                line_tp += tp
                line_fp += fp
                line_fn += fn
                description_hits += detail[0]
                quantity_hits += detail[1]
                price_hits += detail[2]
                amount_hits += detail[3]
                line_compared += detail[4]
                if fn or fp:
                    record_ok = False
            if record_ok:
                records_correct += 1
        for missed_invoice in missed_invoices:
            records_scored += 1
            for field in FIELDS:
                if field not in missed_invoice:
                    continue
                kind = "missing" if missed_invoice.get(field) is None else "present"
                field_hits[kind][1] += 1
                field_hits["all"][1] += 1
                by_category.setdefault(category, [0, 0])
                by_category[category][1] += 1
            line_fn += len(missed_invoice.get("line_items") or [])

    line_precision = _ratio(line_tp, line_tp + line_fp)
    line_recall = _ratio(line_tp, line_tp + line_fn)
    line_f1 = None
    if line_precision is not None and line_recall is not None and line_precision + line_recall:
        line_f1 = 2 * line_precision * line_recall / (line_precision + line_recall)
    result = {
        "dataset": truth["version"],
        "seed": truth["seed"],
        "documents": truth["document_count"],
        "valid_documents_attempted": valid_attempted,
        "valid_documents_parsed": valid_parsed,
        "expected_rejections": rejected_expected,
        "expected_rejections_correct": rejected_correct,
        "field_accuracy": _pack(field_hits["all"]),
        "present_field_accuracy": _pack(field_hits["present"]),
        "missing_field_accuracy": _pack(field_hits["missing"]),
        "complete_record_accuracy": _pack([records_correct, records_scored]),
        "missed_invoices": misses,
        "extra_invoices": extras,
        "line_item_precision": line_precision,
        "line_item_recall": line_recall,
        "line_item_f1": line_f1,
        "line_item_support": {"tp": line_tp, "fp": line_fp, "fn": line_fn},
        "matched_line_field_accuracy": {
            "description": _ratio(description_hits, line_compared),
            "quantity": _ratio(quantity_hits, line_compared),
            "unit_price": _ratio(price_hits, line_compared),
            "line_amount": _ratio(amount_hits, line_compared),
            "compared": line_compared,
        },
        "present_field_accuracy_by_category": {
            key: _pack(value) for key, value in sorted(by_category.items())
        },
        "sample_errors": errors,
    }
    output = Path(os.environ["SCORE_OUTPUT"]) if os.environ.get("SCORE_OUTPUT") else DATASET / "deterministic_score.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: result[key] for key in (
        "documents", "valid_documents_parsed", "present_field_accuracy",
        "missing_field_accuracy", "complete_record_accuracy", "line_item_f1",
        "expected_rejections_correct",
    )}, indent=2))


def _assign(expected: list[dict[str, object]], predicted: list[object]) -> tuple[list[tuple[dict[str, object], object]], list[dict[str, object]], int]:
    unused = list(predicted)
    pairs: list[tuple[dict[str, object], object]] = []
    for invoice in expected:
        number = invoice.get("invoice_number")
        match = None
        if number:
            for candidate in unused:
                if str(getattr(candidate, "invoice_number", "") or "").casefold() == str(number).casefold():
                    match = candidate
                    break
        if match is None and len(expected) == 1 and len(unused) == 1 and not number:
            match = unused[0]
        if match is None:
            continue
        unused.remove(match)
        pairs.append((invoice, match))
    paired = {id(invoice) for invoice, _draft in pairs}
    return pairs, [invoice for invoice in expected if id(invoice) not in paired], len(unused)


def _lines(expected: list[dict[str, object]], predicted: list[object]) -> tuple[int, int, int, tuple[int, int, int, int, int]]:
    unused = list(predicted)
    tp = 0
    description = quantity = price = amount = compared = 0
    for item in expected:
        match = next(
            (
                candidate
                for candidate in unused
                if str(getattr(candidate, "description", "")).casefold() == str(item["description"]).casefold()
            ),
            None,
        )
        if match is None:
            continue
        unused.remove(match)
        tp += 1
        compared += 1
        description += int(str(match.description).casefold() == str(item["description"]).casefold())
        quantity += int(_same(item["quantity"], match.quantity))
        price += int(_same(item["unit_price"], match.unit_price))
        amount += int(_same(item["line_amount"], match.line_amount))
    return tp, len(unused), len(expected) - tp, (description, quantity, price, amount, compared)


def _field(draft: object, field: str) -> object:
    value = getattr(draft, field)
    if field == "invoice_date" and value is not None:
        return str(value)
    return value


def _same(expected: object, observed: object) -> bool:
    if expected is None or observed is None:
        return expected is None and observed is None
    if field_is_money(expected):
        try:
            return Decimal(str(expected)) == Decimal(str(observed))
        except Exception:
            return False
    return str(expected).casefold().strip() == str(observed).casefold().strip()


def field_is_money(value: object) -> bool:
    text = str(value)
    return text.replace(".", "", 1).isdigit()


def _pack(pair: list[int]) -> dict[str, object]:
    correct, total = pair
    ratio = _ratio(correct, total)
    return {"correct": correct, "total": total, "accuracy": ratio, "wilson_95": _wilson(correct, total)}


def _ratio(correct: int, total: int) -> float | None:
    if total == 0:
        return None
    return correct / total


def _wilson(correct: int, total: int) -> list[float] | None:
    if total == 0:
        return None
    z = 1.96
    p = correct / total
    denominator = 1 + z * z / total
    centre = p + z * z / (2 * total)
    margin = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total))
    return [(centre - margin) / denominator, (centre + margin) / denominator]


if __name__ == "__main__":
    main()
