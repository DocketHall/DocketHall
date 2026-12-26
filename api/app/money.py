# Copyright 2026 Ryan Hankins
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

"""Money written as text, such as "$50.00 + $100.00 deposit".

`parse_fee_cents` is the only reader of what is charged: registration, checkout and balances must
agree on it. It reads any stored text. The stricter checks below are for text being saved.

web/src/core/money.js repeats `parse_fee_cents` for the browser. Both are tested against
tests/fixtures/fee_texts.json.
"""

from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal

from .field_errors import field_error

_NUM = r"(?:[0-9]+(?:\.[0-9]{1,2})?|\.[0-9]{1,2})"
_END = r"(?![0-9]|\.[0-9])"
_DOLLAR_RE = re.compile(rf"\$\s*({_NUM}){_END}")
_LEADING_RE = re.compile(rf"({_NUM}){_END}")
_LATER_RE = re.compile(rf"({_NUM})(?:\s*deposit)?$", re.IGNORECASE)
_NEGATIVE_RE = re.compile(r"(?:^\s*-\s*\$?\s*\.?[0-9]|-\s*\$\s*\.?[0-9])")
_ESTIMATE_RE = re.compile(r"-?(?:\d+(?:\.\d+)?|\.\d+)")

# A number with no "$" is only clear when nothing but a unit follows it.
_BARE_RE = re.compile(rf"{_NUM}\s*(?:deposit|each|/\s*[a-z]+|per [a-z]+)?", re.IGNORECASE)
_FREE_RE = re.compile(r"(?:free(?: of charge)?|no (?:charge|fee|cost)|none|n/a|waived)\.?", re.IGNORECASE)
_PLAIN_RE = re.compile(rf"\$?\s*({_NUM})")


def _cents(amount: str) -> int:
    return int((Decimal(amount) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def format_dollars(value: float | Decimal) -> str:
    """"$1,234.50", rounding half a cent up."""
    return f"${Decimal(value).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP):,.2f}"


def exact(value: float | Decimal) -> Decimal:
    """A number as it was typed: 0.65, not the nearest binary fraction to it."""
    return Decimal(str(value))


def round_dollars(value: float | Decimal) -> float:
    """Whole cents, rounding half a cent up. `round()` takes $14.625 down to $14.62."""
    return float(exact(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


_STORED_RE = re.compile(r"\$?\s*((?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]{1,2}0*)?|\.[0-9]{1,2}0*)")
_MAX_STORED_CENTS = 10**15


def read_cents(text: str | None) -> int | None:
    """The exact cents of an amount such as "$1,234.50"; None for empty text.

    Raises ValueError for anything else, rather than guessing, rounding or returning 0.
    """
    clean = str(text or "").strip()
    if not clean:
        return None
    match = _STORED_RE.fullmatch(clean)
    cents = _cents(match.group(1).replace(",", "")) if match else _MAX_STORED_CENTS
    if cents >= _MAX_STORED_CENTS:
        raise ValueError(f"not an exact amount: {clean!r}")
    return cents


def require_one_amount(text: str | None) -> str | None:
    """A field validator: one dollar amount or nothing, such as "$1,500". Kept as it was typed."""
    try:
        read_cents(text)
    except ValueError:
        raise ValueError("Enter one amount, such as $1,500, or leave it empty") from None
    return text


def format_cents(cents: int | None) -> str:
    """Stored cents as "$1,234.50"; "" when there is no amount."""
    return "" if cents is None else format_dollars(Decimal(cents) / 100)


def money_text(text: str | None) -> str:
    """An amount somebody typed, such as "12000", as "$12,000.00". Other text, such as "$50 per hour", stays as written."""
    try:
        return format_cents(read_cents(text))
    except ValueError:
        return str(text).strip()


def parse_estimate_dollars(text: str | None) -> float:
    """The first number in a valuation or estimate typed as free text; 0 when it has none.

    For report totals only. What is charged is read by `parse_fee_cents`.
    """
    match = _ESTIMATE_RE.search(str(text or "").replace("$", "").replace(",", ""))
    return float(match.group(0)) if match else 0.0


def _segments(text: str | None) -> list[str]:
    return [s.strip() for s in str(text or "").replace(",", "").split("+")]


def parse_fee_cents(text: str | None) -> int:
    """The cents a fee text asks for; 0 when it names no amount or a negative one.

    `+` adds amounts (`"$50.00 + $100.00 deposit"`). Other numbers in prose are not added
    (`"$50.00 for 4 hours"`, `"ages 6-12"`). Without a "$", the first part counts only a number it
    starts with, and a later part only a number standing alone or before "deposit".
    """
    total = 0
    for index, segment in enumerate(_segments(text)):
        if _NEGATIVE_RE.search(segment):
            return 0
        match = _DOLLAR_RE.search(segment) or (_LEADING_RE if index == 0 else _LATER_RE).match(segment)
        if match:
            total += _cents(match.group(1))
    return total


def parse_plain_cents(text: str | None) -> int | None:
    """The cents of one amount with no words ("$25", ".50"), 0 for empty or "Free", else None.

    For rates and deposits, which are multiplied or added rather than shown and charged as written.
    """
    clean = str(text or "").replace(",", "").strip()
    if not clean or _FREE_RE.fullmatch(clean):
        return 0
    match = _PLAIN_RE.fullmatch(clean)
    return _cents(match.group(1)) if match else None


_SHOWN_RE = re.compile(
    r"\$?\s*((?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]{1,2})?|\.[0-9]{1,2})(\s*(?:deposit|each|/\s*[a-z]+|per [a-z]+))?",
    re.IGNORECASE,
)


def shown_fee(text: str | None) -> str:
    """A fee typed as "50 + 100 deposit" as people read it: "$50.00 + $100.00 deposit". Words such as "Free" stay as typed.

    web/src/core/money.ts repeats it for the browser. Both are tested against tests/fixtures/shown_fees.json.
    """
    parts = []
    for part in str(text or "").split("+"):
        match = _SHOWN_RE.fullmatch(part.strip())
        parts.append(f"{format_cents(_cents(match[1].replace(',', '')))}{match[2] or ''}" if match else part.strip())
    # An empty part means a plus sign in prose, such as "ages 6+".
    return " + ".join(parts) if len(parts) == 1 or all(parts) else str(text)


def _is_clear_fee(text: str) -> bool:
    """Whether `parse_fee_cents` reads all of what this text says about money."""
    if not text.strip():
        return True
    understood = False
    for index, segment in enumerate(_segments(text)):
        if not any(c.isalnum() or c == "$" for c in segment):
            continue  # what is left of "ages 6+)"
        if _FREE_RE.fullmatch(segment):
            understood = True
            continue
        if _NEGATIVE_RE.search(segment):
            return False
        if "$" in segment:
            if segment.count("$") != 1 or not _DOLLAR_RE.search(segment):
                return False
        elif not (_BARE_RE if index == 0 else _LATER_RE).fullmatch(segment):
            return False
        understood = True
    return understood


def require_fee(text: str, field: str) -> None:
    """Refuse to save a fee that would not be charged as written."""
    if not _is_clear_fee(text):
        raise field_error(
            'Enter a fee such as "$25.00" or "$50.00 + $100.00 deposit", or "Free"', field
        )


def require_plain_amount(text: str, field: str) -> None:
    """Refuse to save a rate or deposit that is not one amount."""
    if parse_plain_cents(text) is None:
        raise field_error('Enter one amount such as "$25.00", or "Free"', field)
