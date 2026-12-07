"""Invoice extraction contracts.

Monetary values are ``Decimal`` in Python and strings in JSON. Binary floats
are not used. A missing line-item list is ``None``. An empty list means the
document explicitly has no line items.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_serializer

PROMPT_VERSION = "v1"
DETERMINISTIC_VERSION = "deterministic-2"

DocumentKind = Literal["invoice", "receipt", "credit_note", "non_invoice", "unknown"]
Pricing = Literal["tax_exclusive", "tax_inclusive", "unknown"]
EvidenceState = Literal["SUPPORTED", "MISSING", "AMBIGUOUS", "CONFLICTING", "UNVERIFIED"]
LineItemState = Literal["present", "empty", "unavailable"]


def _decimal_text(value: Decimal | None) -> str | None:
    if value is None:
        return None
    return format(value, "f")


class LineItemDraft(BaseModel):
    description: str | None = None
    item_identifier: str | None = None
    quantity: Decimal | None = None
    unit_price: Decimal | None = None
    discount: Decimal | None = None
    tax: Decimal | None = None
    line_amount: Decimal | None = None
    quantity_raw: str | None = None
    unit_price_raw: str | None = None
    discount_raw: str | None = None
    tax_raw: str | None = None
    line_amount_raw: str | None = None
    source_sheet: str | None = None
    source_row: int | None = None
    source_cell: str | None = None

    @field_serializer(
        "quantity",
        "unit_price",
        "discount",
        "tax",
        "line_amount",
    )
    def _serialize_decimal(self, value: Decimal | None) -> str | None:
        return _decimal_text(value)


class FieldEvidence(BaseModel):
    field_name: str
    state: EvidenceState
    segment_key: str | None = None
    page_number: int | None = None
    frame_number: int | None = None
    sheet_name: str | None = None
    row_number: int | None = None
    cell_address: str | None = None
    source_text: str | None = None
    coordinate_space: str | None = None


class InvoiceDraft(BaseModel):
    document_type: DocumentKind = "unknown"
    invoice_number: str | None = None
    invoice_number_raw: str | None = None
    invoice_date: date | None = None
    invoice_date_raw: str | None = None
    supplier_name: str | None = None
    customer_name: str | None = None
    subtotal: Decimal | None = None
    tax: Decimal | None = None
    total: Decimal | None = None
    currency: str | None = None
    discount: Decimal | None = None
    shipping: Decimal | None = None
    fees: Decimal | None = None
    rounding: Decimal | None = None
    tax_rate: Decimal | None = None
    pricing: Pricing = "unknown"
    subtotal_raw: str | None = None
    tax_raw: str | None = None
    total_raw: str | None = None
    line_items: list[LineItemDraft] | None = None
    warnings: list[str] = Field(default_factory=list)
    evidence: list[FieldEvidence] = Field(default_factory=list)
    method: Literal["deterministic", "llm"] = "deterministic"
    segment_keys: list[str] = Field(default_factory=list)

    @field_serializer(
        "subtotal",
        "tax",
        "total",
        "discount",
        "shipping",
        "fees",
        "rounding",
        "tax_rate",
    )
    def _serialize_decimal(self, value: Decimal | None) -> str | None:
        return _decimal_text(value)

    @field_serializer("invoice_date")
    def _serialize_date(self, value: date | None) -> str | None:
        return None if value is None else value.isoformat()
