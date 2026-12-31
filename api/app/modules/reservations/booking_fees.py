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

"""What a rental and a place in a program cost, and how the fee of each is written.

A city writes the prices as formulas (`fee_formulas`). They are worked out here when somebody books. The booking then
keeps the amounts, so that a new price changes only what is booked after it.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from fractions import Fraction
import re

from ...values.fee_formulas import Formula, FormulaError, Measure, read_formula
from ...values.field_errors import field_error
from ...values.money import cents_or_zero, format_cents, parse_fee_cents, parse_plain_cents
from ...db.rows import Row
from ...text.words import counted
from .reservation_rules import SHORTEST_RENTAL_MINUTES

HOURS = Measure("hours", "hour", ("hr", "hrs"), samples=(Fraction(1, 2), 1, 2, 4, 8, 24))
DAYS = Measure("days", "day", samples=(1, 5, 30, 365))
WEEKS = Measure("weeks", "week", ("wk", "wks"), samples=(1, 1, 5, 53))

_PER_DAY_RE = re.compile(r"(/|\bper\b)\s*(day|24\s*hrs?)$", re.IGNORECASE)


# ------------------------------------------------------------------ what staff type


def _stored(text: str, measures: tuple[Measure, ...] = ()) -> Formula:
    """The formula of a saved price. One that is empty charges nothing."""
    return read_formula(text or "$0.00", measures)


def _daily_fee(typed: str) -> str:
    """An amount, or a formula without hours. "$75 per day" is "$75.00"."""
    return read_formula(_PER_DAY_RE.sub("", typed)).text if typed else "$0.00"


def _hourly_fee(typed: str) -> str:
    """A formula with hours, or "" for a facility rented only by the day. An amount alone is a rate: "25" is "$25.00 per hour"."""
    if not typed:
        return ""
    formula = read_formula(typed, (HOURS,))
    if formula.is_one_amount and formula.cents():
        return formula.each(HOURS).text
    if not formula.uses(HOURS) and formula.cents():
        raise FormulaError(f"Say what is charged for each hour, such as {formula.text} per hour")
    _try_every_length(formula)
    return formula.text


def _try_every_length(formula: Formula) -> None:
    """Refuse a price that cannot be charged for some length of time, so that no resident is the first to find it."""
    for minutes in range(SHORTEST_RENTAL_MINUTES, 24 * 60):
        try:
            formula.cents(hours=Fraction(minutes, 60))
        except FormulaError as exc:
            raise FormulaError(f"{exc} for {_length(minutes)}") from None


def _deposit(typed: str) -> str:
    """One amount, or "" for none."""
    cents = cents_or_zero(typed) if parse_plain_cents(typed) is None else parse_plain_cents(typed)
    return format_cents(cents) if cents else ""


def _program_fee(typed: str) -> str:
    return read_formula(typed, (DAYS, WEEKS)).text if typed else "$0.00"


# How the price in each column is read, and what it is called. Each gives the text to store, or raises ValueError.
FACILITY_PRICES = {"daily_fee": _daily_fee, "hourly_fee": _hourly_fee, "deposit_amount": _deposit}
PROGRAM_PRICES = {"fee_amount": _program_fee}


def require_prices(typed: dict, readers: Mapping[str, Callable[[str], str]]) -> dict[str, str]:
    """The prices among what staff typed, as they are stored. Refuses one that cannot be read."""
    read = {}
    for column in readers.keys() & typed.keys():
        try:
            read[column] = readers[column](typed[column].strip())
        except ValueError as exc:
            raise field_error(str(exc), column) from None
    return read


# ------------------------------------------------------------------ what a booking costs


@dataclass(frozen=True)
class Price:
    """What somebody pays: the fee, and a deposit that is given back."""

    fee_cents: int
    deposit_cents: int = 0
    # How the fee was worked out, such as "$25.00 per hour for 2 hours". "" for a fixed price.
    how: str = ""

    @property
    def total_cents(self) -> int:
        return self.fee_cents + self.deposit_cents


def _length(minutes: int) -> str:
    hours, rest = divmod(minutes, 60)
    return " ".join(part for part in (counted(hours, "hour") if hours else "", counted(rest, "minute") if rest else "") if part)


def _hourly_price(facility: Row | dict, minutes: int) -> tuple[int, str]:
    formula = _stored(facility["hourly_fee"], (HOURS,))
    rounds_up = facility["hour_rounding"] == "up" and minutes % 60 > 0
    hours = Fraction(minutes // 60 + 1) if rounds_up else Fraction(minutes, 60)
    cents, day = formula.cents(hours=hours), _stored(facility["daily_fee"]).cents()
    # Some hours never cost more than the whole day.
    if 0 < day < cents:
        return day, "the full-day price, which is less than these hours at the hourly rate"
    charged = f", charged as {counted(int(hours), 'hour')}" if rounds_up else ""
    return cents, f"{formula.text} for {_length(minutes)}{charged}" if cents else ""


def rental_price(facility: Row | dict, rental_mode: str, minutes: int) -> Price:
    """What a facility costs for a whole day, or for so many minutes of an hourly rental."""
    if rental_mode == "hourly":
        cents, how = _hourly_price(facility, minutes)
    else:
        cents, how = _stored(facility["daily_fee"]).cents(), ""
    return Price(cents, parse_plain_cents(facility["deposit_amount"]) or 0, how)


def hourly_examples(facility: Row | dict) -> str:
    """What some lengths of time cost, for staff to check a formula they wrote. "" without an hourly price."""
    if not facility["hourly_fee"]:
        return ""
    return ", ".join(f"{_length(minutes)}: {format_cents(_hourly_price(facility, minutes)[0])}" for minutes in (60, 150, 480))


def program_price(program: Row | dict) -> Price:
    """What a place costs. A week that has begun counts as one."""
    formula = _stored(program["fee_amount"], (DAYS, WEEKS))
    days = ((program["end_date"] or program["start_date"]) - program["start_date"]).days + 1
    weeks = (days + 6) // 7
    used = " and ".join(counted(n, m.one) for m, n in ((WEEKS, weeks), (DAYS, days)) if formula.uses(m))
    cents = formula.cents(days=days, weeks=weeks)
    return Price(cents, how=f"{formula.text} for {used}" if used and cents else "")


def require_program_price(program: Row | dict) -> None:
    """Refuse a price that comes to more than can be charged for a program of this length."""
    try:
        program_price(program)
    except FormulaError as exc:
        raise field_error(str(exc), "fee_amount") from None


# ------------------------------------------------------------------ the fee of a booking


def fee_text(fee_cents: int, deposit_cents: int = 0, note: str = "") -> str:
    """A fee as every screen and email writes it: "$50.00 + $100.00 deposit".

    ``note`` is shown when nothing is charged: what an old fee said that named no amount, such as "Call us".
    """
    if deposit_cents:
        return f"{format_cents(fee_cents)} + {format_cents(deposit_cents)} deposit"
    return format_cents(fee_cents) if fee_cents else note or "Free"


def booked_fee(booking: Row) -> dict:
    """The fee of a reservation as answers carry it. The total is what is paid."""
    price = Price(booking["fee_cents"], booking["deposit_cents"], booking["fee_note"])
    return {
        "fee_cents": price.fee_cents, "deposit_cents": price.deposit_cents, "total_cents": price.total_cents,
        "fee_note": price.how, "fee_text": fee_text(price.fee_cents, price.deposit_cents, price.how),
    }


def place_fee(registration: Row) -> dict:
    """The fee of a program registration as answers carry it."""
    cents, note = registration["fee_cents"], registration["fee_note"]
    return {"total_cents": cents, "fee_note": note, "fee_text": fee_text(cents, note=note)}


# ------------------------------------------------------------------ fees from before they were amounts

_AMOUNT_ALONE_RE = re.compile(r"\$?\s*[0-9.,]+(\s*deposit)?|free|no charge|", re.IGNORECASE)


@dataclass(frozen=True)
class OldFee:
    """A fee that was kept as text, as it was charged."""

    fee_cents: int
    deposit_cents: int
    # The whole text when it said more than the amounts do.
    words: str


def read_old_fee(text: str) -> OldFee:
    parts = [part.strip() for part in text.split("+")]
    total = parse_fee_cents(text)
    held = sum(parse_fee_cents(f"0 + {part}") for part in parts if "deposit" in part.lower())
    deposit_cents = min(held, total)
    plain = all(_AMOUNT_ALONE_RE.fullmatch(part) for part in parts)
    return OldFee(total - deposit_cents, deposit_cents, "" if plain else text.strip())
