"""Invoice review contracts. Money is serialized as a string."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_serializer


class LineItemResponse(BaseModel):
    sequence: int
    description: str | None
    item_identifier: str | None
    quantity: Decimal | None
    unit_price: Decimal | None
    discount: Decimal | None
    tax: Decimal | None
    line_amount: Decimal | None
    source_sheet: str | None
    source_row: int | None
    source_cell: str | None

    @field_serializer("quantity", "unit_price", "discount", "tax", "line_amount")
    def _money(self, value: Decimal | None) -> str | None:
        return None if value is None else format(value, "f")


class EvidenceResponse(BaseModel):
    field_name: str
    state: str
    segment_key: str | None
    page_number: int | None
    sheet_name: str | None
    row_number: int | None
    cell_address: str | None
    source_text: str | None


class FindingResponse(BaseModel):
    rule_id: str
    severity: str
    message: str
    field_name: str | None
    invoice_id: uuid.UUID | None


class CorrectionResponse(BaseModel):
    field_name: str
    previous_value: str | None
    new_value: str | None


class InvoiceResponse(BaseModel):
    id: uuid.UUID
    sequence: int
    version: int
    document_type: str
    invoice_number: str | None
    invoice_date: date | None
    invoice_date_raw: str | None
    supplier_name: str | None
    customer_name: str | None
    subtotal: Decimal | None
    tax: Decimal | None
    total: Decimal | None
    currency: str | None
    method: str
    line_items_state: str
    review_state: str
    warnings: list[str]
    line_items: list[LineItemResponse]
    evidence: list[EvidenceResponse]
    corrections: list[CorrectionResponse] = Field(default_factory=list)

    @field_serializer("subtotal", "tax", "total")
    def _money(self, value: Decimal | None) -> str | None:
        return None if value is None else format(value, "f")


class InvoiceListResponse(BaseModel):
    invoices: list[InvoiceResponse]
    findings: list[FindingResponse]


class CorrectionRequest(BaseModel):
    version: int = Field(ge=1)
    field_name: Literal[
        "invoice_number",
        "supplier_name",
        "customer_name",
        "currency",
        "invoice_date",
        "subtotal",
        "tax",
        "total",
    ]
    value: str | None = None


class ReviewRequest(BaseModel):
    version: int = Field(ge=1)
    decision: Literal["accept", "reject"]
    note: str | None = Field(default=None, max_length=1000)


class ReviewResponse(BaseModel):
    invoice_id: uuid.UUID
    version: int
    review_state: str
    document_status: str
    updated_at: datetime
