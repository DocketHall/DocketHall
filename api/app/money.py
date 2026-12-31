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

"""Money written as text. Every reader and writer of dollar amounts is here.

- `read_cents` reads what a person types as one exact amount. `require_amount` does so for a field that must be filled in,
  and `read_signed_cents` for one that may be a credit.
- `Fee` is a fee and its deposit in cents, as rentals and programs store them. `read_fee` and `require_fee` read one from
  a text such as "$50.00 + $100.00 deposit", and `Fee.text` writes it.
- `parse_plain_cents` reads a rate or deposit, which may also say "Free", and `require_plain_amount` one that somebody typed.
- `parse_fee_cents` reads what a fee text of a permit or bill asks for.
- `parse_estimate_dollars` reads valuations for report totals.
- `format_cents` and `format_dollars` write every amount.

web/src/core/money.ts repeats `read_cents`, `parse_fee_cents` and `shown_fee` for the browser. Both sides are tested
against the files in tests/fixtures.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from .field_errors import field_error
from .rows import Row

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
# An hourly rate names no total: "$150 + $100/hr after 1 hr" is not $250.
_HOURLY_RE = re.compile(r"(?:/\s*|\b(?:per|an|each)\s+)(?:hr|hour)s?\b|\bhourly\b", re.IGNORECASE)
_UNIT_RE = re.compile(r"/|\b(?:per|each)\b", re.IGNORECASE)
_WITH_COMMAS_RE = re.compile(r"[0-9][0-9,]*,[0-9]+")
_THOUSANDS_RE = re.compile(r"[0-9]{1,3}(?:,[0-9]{3})+")


def _cents(amount: str) -> int:
    return int(Decimal(amount) * 100)  # every pattern here allows whole cents only, so nothing is cut off


def format_dollars(value: float | Decimal) -> str:
    """"$1,234.50", rounding half a cent up. A credit is "-$1,234.50"."""
    amount = Decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return f"{'-' if amount < 0 else ''}${abs(amount):,.2f}"


def exact(value: float | Decimal) -> Decimal:
    """A number as it was typed: 0.65, not the nearest binary fraction to it."""
    return Decimal(str(value))


def round_dollars(value: float | Decimal) -> float:
    """Whole cents, rounding half a cent up. `round()` takes $14.625 down to $14.62."""
    return float(exact(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


_STORED_RE = re.compile(r"\$?\s*((?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]{1,2}0*)?|\.[0-9]{1,2}0*)")
_MAX_STORED_CENTS = 10**15


def read_cents(text: str | float | None) -> int | None:
    """The exact cents of an amount such as "$1,234.50", or a number a program sent; None for empty text.

    Raises ValueError for anything else, rather than guessing, rounding or returning 0.
    """
    clean = "" if text is None else str(text).strip()
    if not clean:
        return None
    match = _STORED_RE.fullmatch(clean)
    cents = _cents(match.group(1).replace(",", "")) if match else _MAX_STORED_CENTS
    if cents >= _MAX_STORED_CENTS:
        raise ValueError(f"not an exact amount: {clean!r}")
    return cents


def read_signed_cents(text: str | float | None) -> int | None:
    """`read_cents` for an amount that may be a credit, such as "-$5.00"."""
    clean = "" if text is None else str(text).strip()
    cents = read_cents(clean.removeprefix("-"))
    return -cents if cents and clean.startswith("-") else cents


# The largest single amount taken for a charge or a payment: more is a slip, and does not fit the columns.
MAX_ENTERED_CENTS = 2_000_000_000


def _entered_cents(text: str | float | None) -> int:
    """The cents typed in a field for one amount, 0 when it is empty. Raises ValueError saying what to enter instead."""
    try:
        cents = read_signed_cents(text) or 0
    except ValueError:
        raise ValueError("Enter a dollar amount, such as $1,234.50") from None
    if cents > MAX_ENTERED_CENTS:
        raise ValueError(f"Enter at most {format_cents(MAX_ENTERED_CENTS)}")
    return cents


def cents_above_zero(text: str | float | None) -> int:
    """The cents of an amount that must be given. Raises ValueError saying what to enter instead."""
    cents = _entered_cents(text)
    if cents <= 0:
        raise ValueError("Enter an amount above zero, such as $65.00")
    return cents


def require_amount(text: str | None, field: str) -> int:
    """`cents_above_zero` for a route: the error names the field for the form."""
    try:
        return cents_above_zero(text)
    except ValueError as exc:
        raise field_error(str(exc), field) from None


def optional_amount(text: str | None, field: str) -> int:
    """The cents typed in a field that may be left empty or zero."""
    try:
        cents = _entered_cents(text)
        if cents < 0:
            raise ValueError("The amount cannot be less than zero")
    except ValueError as exc:
        raise field_error(str(exc), field) from None
    return cents


def require_one_amount(text: str | None) -> str | None:
    """A field validator: one dollar amount or nothing, such as "$1,500". Kept as it was typed."""
    try:
        cents = read_cents(text)
    except ValueError:
        raise ValueError("Enter one amount, such as $1,500, or leave it empty") from None
    if cents and cents > MAX_ENTERED_CENTS:
        raise ValueError(f"Enter at most {format_cents(MAX_ENTERED_CENTS)}")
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


def _part_cents(segment: str, *, first: bool) -> int:
    """The amount that one part of a fee, between plus signs, names."""
    match = _DOLLAR_RE.search(segment) or (_LEADING_RE if first else _LATER_RE).match(segment)
    return _cents(match.group(1)) if match else 0


def parse_fee_cents(text: str | None) -> int:
    """The cents a fee text asks for; 0 when it names no amount or a negative one.

    `+` adds amounts (`"$50.00 + $100.00 deposit"`). Other numbers in prose are not added
    (`"$50.00 for 4 hours"`, `"ages 6-12"`). Without a "$", the first part counts only a number it
    starts with, and a later part only a number standing alone or before "deposit".
    """
    segments = _segments(text)
    if any(_NEGATIVE_RE.search(segment) for segment in segments):
        return 0
    return sum(_part_cents(segment, first=index == 0) for index, segment in enumerate(segments))


def parse_plain_cents(text: str | None) -> int | None:
    """The cents of one amount with no words ("$25", ".50"), 0 for empty or "Free", else None.

    For rates and deposits, which are multiplied or added rather than shown and charged as written.
    """
    clean = str(text or "").strip()
    if not clean or _FREE_RE.fullmatch(clean):
        return 0
    try:
        return read_cents(clean)
    except ValueError:
        return None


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


def _is_clear_part(part: str, *, first: bool) -> bool:
    """Whether this part of a fee, between plus signs, is one amount or "Free"."""
    if _FREE_RE.fullmatch(part):
        return True
    if _NEGATIVE_RE.search(part) or (not first and _UNIT_RE.search(part)):
        return False  # "$50 + $10 per child" names no total
    if "$" in part:
        return part.count("$") == 1 and bool(_DOLLAR_RE.search(part))
    return bool((_BARE_RE if first else _LATER_RE).fullmatch(part))


def _is_clear_fee(text: str) -> bool:
    """Whether `parse_fee_cents` reads all of what this text says about money."""
    if not text.strip():
        return True
    if _HOURLY_RE.search(text) or not all(_THOUSANDS_RE.fullmatch(number) for number in _WITH_COMMAS_RE.findall(text)):
        return False  # "$1,23" may mean 1.23 or 123
    # What is left of "ages 6+)" says nothing.
    parts = [_is_clear_part(part, first=index == 0) for index, part in enumerate(_segments(text)) if any(c.isalnum() or c == "$" for c in part)]
    return bool(parts) and all(parts)


@dataclass(frozen=True)
class Fee:
    """What somebody pays, and the deposit they pay with it, as the columns `fee_amount_cents` and `deposit_amount_cents` hold them."""

    cents: int = 0
    deposit_cents: int = 0

    @classmethod
    def of(cls, row: Row | dict) -> Fee:
        return cls(row["fee_amount_cents"], row["deposit_amount_cents"])

    @property
    def columns(self) -> dict[str, int]:
        return {"fee_amount_cents": self.cents, "deposit_amount_cents": self.deposit_cents}

    @property
    def total_cents(self) -> int:
        return self.cents + self.deposit_cents

    @property
    def text(self) -> str:
        """"$50.00 + $100.00 deposit", which `read_fee` reads back."""
        deposit = f" + {format_cents(self.deposit_cents)} deposit" if self.deposit_cents else ""
        return format_cents(self.cents) + deposit

    @property
    def in_words(self) -> str:
        """`text` for a message, where nothing to pay is "Free"."""
        return self.text if self.total_cents else "Free"


def read_fee(text: str) -> Fee:
    """The fee that a text such as "$50.00 + $100.00 deposit" names, none when it is empty or "Free".

    Raises ValueError, saying what to enter instead, for a text that would not be charged as written.
    """
    if not _is_clear_fee(text):
        raise ValueError('Enter a fee such as "$25.00" or "$50.00 + $100.00 deposit", or "Free". An hourly rate is not a total')
    cents = deposit = 0
    for index, segment in enumerate(_segments(text)):
        amount = _part_cents(segment, first=index == 0)
        if "deposit" in segment.lower():
            deposit += amount
        else:
            cents += amount
    if cents + deposit > MAX_ENTERED_CENTS:
        raise ValueError(f"Enter at most {format_cents(MAX_ENTERED_CENTS)}")
    return Fee(cents, deposit)


def require_fee(text: str, field: str) -> Fee:
    """`read_fee` for a route: the error names the field for the form."""
    try:
        return read_fee(text)
    except ValueError as exc:
        raise field_error(str(exc), field) from None


def require_plain_amount(text: str, field: str) -> int:
    """The cents of a rate or deposit that somebody typed. Refuses one that is not one amount."""
    cents = parse_plain_cents(text)
    if cents is None:
        raise field_error('Enter one amount such as "$25.00", or "Free"', field)
    if cents > MAX_ENTERED_CENTS:
        raise field_error(f"Enter at most {format_cents(MAX_ENTERED_CENTS)}", field)
    return cents
