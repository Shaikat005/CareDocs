"""Conservative date and money normalization.

Ambiguous values stay null. The original text is preserved by the caller.
"""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation

_ISO = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
_SLASH = re.compile(r"^(\d{1,2})[./](\d{1,2})[./](\d{4})$")
_CURRENCY = re.compile(r"\b([A-Z]{3})\b")


def parse_date(raw: str | None) -> tuple[date | None, bool]:
    """Return ``(date, ambiguous)``. Ambiguous dates are not normalized."""
    if raw is None:
        return None, False
    text = raw.strip()
    iso = _ISO.match(text)
    if iso:
        return _safe_date(int(iso.group(1)), int(iso.group(2)), int(iso.group(3))), False
    slash = _SLASH.match(text)
    if not slash:
        return None, False
    first = int(slash.group(1))
    second = int(slash.group(2))
    year = int(slash.group(3))
    if first > 12 and second > 12:
        return None, False
    if first > 12:
        return _safe_date(year, second, first), False
    if second > 12:
        return _safe_date(year, first, second), False
    return None, True


def parse_money(raw: str | None) -> tuple[Decimal | None, str | None, bool]:
    """Return ``(amount, currency, ambiguous)``.

    A trailing ISO currency code is kept. A symbol such as ``$`` is not treated
    as a currency. ``1,234`` is ambiguous and is not converted.
    """
    if raw is None or not raw.strip():
        return None, None, False
    text = raw.strip()
    negative = False
    accounting = re.match(r"\(([^)]+)\)\s*(.*)$", text)
    if (
        accounting
        and re.search(r"\d", accounting.group(1))
        and re.fullmatch(r"[A-Za-z]{3}", accounting.group(1).strip()) is None
    ):
        negative = True
        text = f"{accounting.group(1)} {accounting.group(2)}".strip()
    else:
        text = re.sub(r"\(([A-Za-z]{3})\)", r"\1", text)
    codes = _CURRENCY.findall(text)
    currency = codes[0] if len(codes) == 1 else None
    ambiguous_currency = len(codes) > 1
    number = re.sub(r"[^0-9,.\-]", "", text)
    if not number or number in {"-", ".", ",", "-.", "-,"}:
        return None, currency, True
    if number.startswith("-"):
        negative = True
        number = number[1:]
    amount, ambiguous_number = _decimal(number)
    if amount is None:
        return None, currency, True
    if negative:
        amount = -amount
    return amount, currency, ambiguous_currency or ambiguous_number


def _decimal(number: str) -> tuple[Decimal | None, bool]:
    if "," in number and "." in number:
        if number.rfind(",") > number.rfind("."):
            number = number.replace(".", "").replace(",", ".")
        else:
            number = number.replace(",", "")
    elif "," in number:
        parts = number.split(",")
        if len(parts) == 2 and len(parts[1]) == 2 and parts[0].isdigit():
            number = parts[0] + "." + parts[1]
        elif (
            len(parts) > 2
            and all(len(part) == 3 for part in parts[1:])
            and parts[0].isdigit()
        ):
            number = "".join(parts)
        else:
            return None, True
    elif number.count(".") > 1:
        parts = number.split(".")
        if all(len(part) == 3 for part in parts[1:]):
            number = "".join(parts)
        else:
            return None, True
    try:
        return Decimal(number), False
    except InvalidOperation:
        return None, True


def _safe_date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None
