"""Decimal comparisons for invoice arithmetic.

Null means the source did not state the value. It is not coerced to zero.
"""

from __future__ import annotations

from decimal import Decimal

TOLERANCE = Decimal("0.01")


def close(left: Decimal, right: Decimal) -> bool:
    return abs(left - right) <= TOLERANCE


def line_expected(
    quantity: Decimal | None,
    unit_price: Decimal | None,
    discount: Decimal | None,
    tax: Decimal | None,
) -> tuple[Decimal | None, bool]:
    """Return ``(expected, reliable)``.

    Tax on a line makes the expected amount unreliable unless it is absent.
    """
    if quantity is None or unit_price is None:
        return None, False
    if tax is not None:
        return None, False
    amount = quantity * unit_price
    if discount is not None:
        amount -= discount
    return amount, True


def stated_total(
    *,
    subtotal: Decimal | None,
    tax: Decimal | None,
    discount: Decimal | None,
    shipping: Decimal | None,
    fees: Decimal | None,
    rounding: Decimal | None,
    pricing: str,
) -> tuple[Decimal | None, bool]:
    """Return ``(expected total, reliable)``.

    Tax-inclusive invoices and missing components are not given a guessed total.
    """
    if pricing == "tax_inclusive":
        return None, False
    if subtotal is None:
        return None, False
    amount = subtotal
    if tax is not None:
        amount += tax
    if discount is not None:
        amount -= discount
    if shipping is not None:
        amount += shipping
    if fees is not None:
        amount += fees
    if rounding is not None:
        amount += rounding
    return amount, True
