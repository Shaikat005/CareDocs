"""Deterministic spreadsheet and CSV field mapping.

Header aliases must be unambiguous. Conflicting columns are recorded and the
sheet is left for review instead of being forced into one field.
"""

from __future__ import annotations

import re

from app.extraction.contracts import InvoiceDraft, LineItemDraft
from app.extraction.normalization import parse_date, parse_money
from app.models.records import DocumentSegment

_ALIASES: dict[str, tuple[str, ...]] = {
    "invoice_number": ("invoice", "invoice no", "invoice number", "inv no", "inv #", "invoice #"),
    "invoice_date": ("invoice date", "date", "inv date"),
    "supplier_name": ("supplier", "vendor", "from", "supplier name"),
    "customer_name": ("customer", "bill to", "client", "customer name"),
    "subtotal": ("subtotal", "sub total"),
    "tax": ("tax", "vat", "gst"),
    "total": ("total", "amount due", "grand total", "invoice total"),
    "currency": ("currency",),
    "description": ("description", "item", "details", "line description"),
    "item_identifier": ("sku", "item code", "item id", "item number"),
    "quantity": ("qty", "quantity"),
    "unit_price": ("unit price", "price", "rate"),
    "discount": ("discount",),
    "line_tax": ("line tax",),
    "line_amount": ("amount", "line total", "line amount"),
}


def extract_tables(segments: list[DocumentSegment]) -> tuple[list[InvoiceDraft], list[str]]:
    drafts: list[InvoiceDraft] = []
    warnings: list[str] = []
    for segment in segments:
        for table in segment.tables or []:
            rows = table.get("rows") if isinstance(table, dict) else None
            if not rows:
                continue
            mapped, conflict = _map_header(rows[0])
            if conflict:
                warnings.append(
                    f"Sheet {segment.sheet_name or segment.segment_key} has ambiguous headers."
                )
                continue
            if "invoice_number" not in mapped and "total" not in mapped:
                label = segment.sheet_name or segment.segment_key
                warnings.append(f"Sheet {label} has no invoice header mapping.")
                continue
            drafts.extend(_rows_to_invoices(segment, rows[1:], mapped))
    return drafts, warnings


def _map_header(header: list[object]) -> tuple[dict[str, int], bool]:
    found: dict[str, int] = {}
    conflict = False
    for index, cell in enumerate(header):
        label = _normalize_header(str(cell or ""))
        if not label:
            continue
        for field_name, aliases in _ALIASES.items():
            if label in aliases:
                if field_name in found:
                    conflict = True
                found[field_name] = index
    return found, conflict


def _rows_to_invoices(
    segment: DocumentSegment, rows: list[object], mapped: dict[str, int]
) -> list[InvoiceDraft]:
    grouped: dict[str, InvoiceDraft] = {}
    order: list[str] = []
    for offset, raw in enumerate(rows, start=2):
        if not isinstance(raw, list):
            continue
        values = [None if cell is None else str(cell) for cell in raw]
        if not any(values):
            continue
        number = _cell(values, mapped.get("invoice_number"))
        key = number or f"row-{offset}"
        draft = grouped.get(key)
        if draft is None:
            draft = _header_draft(segment, values, mapped, number)
            grouped[key] = draft
            order.append(key)
        line = _line(values, mapped, segment, offset)
        if line is not None:
            if draft.line_items is None:
                draft.line_items = []
            draft.line_items.append(line)
    return [grouped[key] for key in order]


def _header_draft(
    segment: DocumentSegment,
    values: list[str | None],
    mapped: dict[str, int],
    number: str | None,
) -> InvoiceDraft:
    date_raw = _cell(values, mapped.get("invoice_date"))
    parsed_date, ambiguous_date = parse_date(date_raw)
    total_raw = _cell(values, mapped.get("total"))
    total, total_currency, total_ambiguous = parse_money(total_raw)
    subtotal_raw = _cell(values, mapped.get("subtotal"))
    subtotal, _, subtotal_ambiguous = parse_money(subtotal_raw)
    tax_raw = _cell(values, mapped.get("tax"))
    tax, _, tax_ambiguous = parse_money(tax_raw)
    currency = _cell(values, mapped.get("currency")) or total_currency
    warnings: list[str] = []
    if ambiguous_date:
        warnings.append("The invoice date is ambiguous and was not normalized.")
        parsed_date = None
    if total_ambiguous or subtotal_ambiguous or tax_ambiguous:
        warnings.append("A monetary value is ambiguous and was not normalized.")
    return InvoiceDraft(
        document_type="invoice" if number else "unknown",
        invoice_number=number,
        invoice_number_raw=number,
        invoice_date=parsed_date,
        invoice_date_raw=date_raw,
        supplier_name=_cell(values, mapped.get("supplier_name")),
        customer_name=_cell(values, mapped.get("customer_name")),
        subtotal=None if subtotal_ambiguous else subtotal,
        tax=None if tax_ambiguous else tax,
        total=None if total_ambiguous else total,
        currency=currency,
        subtotal_raw=subtotal_raw,
        tax_raw=tax_raw,
        total_raw=total_raw,
        line_items=[] if "description" in mapped or "line_amount" in mapped else None,
        warnings=warnings,
        method="deterministic",
        segment_keys=[segment.segment_key],
    )


def _line(
    values: list[str | None],
    mapped: dict[str, int],
    segment: DocumentSegment,
    row_number: int,
) -> LineItemDraft | None:
    description = _cell(values, mapped.get("description"))
    amount_raw = _cell(values, mapped.get("line_amount"))
    if description is None and amount_raw is None:
        return None
    quantity_raw = _cell(values, mapped.get("quantity"))
    price_raw = _cell(values, mapped.get("unit_price"))
    quantity, _, quantity_ambiguous = parse_money(quantity_raw)
    price, _, price_ambiguous = parse_money(price_raw)
    amount, _, amount_ambiguous = parse_money(amount_raw)
    return LineItemDraft(
        description=description,
        item_identifier=_cell(values, mapped.get("item_identifier")),
        quantity=None if quantity_ambiguous else quantity,
        unit_price=None if price_ambiguous else price,
        line_amount=None if amount_ambiguous else amount,
        quantity_raw=quantity_raw,
        unit_price_raw=price_raw,
        line_amount_raw=amount_raw,
        source_sheet=segment.sheet_name,
        source_row=row_number,
        source_cell=_address(mapped.get("line_amount"), row_number),
    )


_LINE_HEADER = re.compile(r"(?i)^description\s+qty\s+unit\s+price\s+amount\s*$")
_OTHER_HEADER = re.compile(r"(?i)^description\b.+\b(qty|quantity|amount|discount|tax)\b")
_LINE_STOP = re.compile(r"(?i)^(subtotal|tax|vat|gst|total|amount due|grand total)\b")
_AMBIGUOUS_ROW = (
    "A continuation row had more numeric values than quantity, unit price, and amount."
)


def lines_for_span(segments: list[DocumentSegment]) -> tuple[list[LineItemDraft], list[str]]:
    """Read line items for one invoice, including a continuation page.

    A header on an earlier page of this span applies to later pages of the same
    span. A different header clears that schema. Repeated rows are kept once.
    """
    from app.processing.pdf import split_description_line

    items = lines_from_tables(segments)
    warnings: list[str] = []
    schema = False
    seen = {_line_key(item) for item in items}
    for segment in segments:
        for offset, raw_line in enumerate((segment.text or "").splitlines(), start=1):
            line = raw_line.strip()
            if not line:
                continue
            if _LINE_HEADER.match(line):
                schema = True
                continue
            if _OTHER_HEADER.match(line):
                schema = False
                continue
            if not schema or _LINE_STOP.match(line):
                continue
            parsed, ambiguous = split_description_line(line)
            if ambiguous:
                if _AMBIGUOUS_ROW not in warnings:
                    warnings.append(_AMBIGUOUS_ROW)
                continue
            if parsed is None:
                continue
            description, quantity_raw, price_raw, amount_raw = parsed
            quantity, _, quantity_ambiguous = parse_money(quantity_raw)
            price, _, price_ambiguous = parse_money(price_raw)
            amount, _, amount_ambiguous = parse_money(amount_raw)
            item = LineItemDraft(
                description=description,
                quantity=None if quantity_ambiguous else quantity,
                unit_price=None if price_ambiguous else price,
                line_amount=None if amount_ambiguous else amount,
                quantity_raw=quantity_raw,
                unit_price_raw=price_raw,
                line_amount_raw=amount_raw,
                source_row=offset,
            )
            key = _line_key(item)
            if key in seen:
                continue
            seen.add(key)
            items.append(item)
    return items, warnings


def _line_key(item: LineItemDraft) -> tuple[str, str, str, str]:
    return (
        (item.description or "").casefold(),
        str(item.quantity),
        str(item.unit_price),
        str(item.line_amount),
    )


def lines_from_tables(segments: list[DocumentSegment]) -> list[LineItemDraft]:
    """Read line items from tables that already name description and amount columns."""
    items: list[LineItemDraft] = []
    for segment in segments:
        for table in segment.tables or []:
            rows = table.get("rows") if isinstance(table, dict) else getattr(table, "rows", None)
            if not rows:
                continue
            mapped, conflict = _map_header(rows[0])
            if conflict or "description" not in mapped or "line_amount" not in mapped:
                continue
            for offset, raw in enumerate(rows[1:], start=2):
                if not isinstance(raw, list):
                    continue
                values = [None if cell is None else str(cell) for cell in raw]
                line = _line(values, mapped, segment, offset)
                if line is not None:
                    items.append(line)
    return items


def _normalize_header(label: str) -> str:
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", label.strip())
    spaced = spaced.replace("_", " ").replace("-", " ")
    return re.sub(r"\s+", " ", spaced).strip().lower()


def _cell(values: list[str | None], index: int | None) -> str | None:
    if index is None or index >= len(values):
        return None
    value = values[index]
    if value is None or value.strip() == "":
        return None
    return value.strip()


def _address(index: int | None, row_number: int) -> str | None:
    if index is None:
        return None
    return f"{_column_name(index + 1)}{row_number}"


def _column_name(number: int) -> str:
    name = ""
    while number:
        number, remainder = divmod(number - 1, 26)
        name = chr(65 + remainder) + name
    return name
