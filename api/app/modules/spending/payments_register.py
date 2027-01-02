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

"""Reads the Disbursements Register report of CTAS: every check and electronic payment, payroll too.

A payment starts on a line with a date, which has its first account. Lines without a date go on with its texts or give a further
account, and "Total For Check" ends it. What does not add up to the totals that the report prints is refused.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from ...refusals import Refusal
from ...values.dates import parse_date
from ...values.money import format_cents
from .report_lines import DAY, cells_of, cents_in, lines_of, text_of

# Only the first page has the title. Every page has these headings.
HEADING = "F-A-O-P"
_HEADINGS = "Date Vendor Check # Description Void Account Name F-A-O-P Total"
NOT_ONE = "This is not a Disbursements Register report of CTAS. Save that report as a PDF and choose it here."


@dataclass
class Payment:
    day: date
    number: str
    vendor: str
    description: str
    voided: bool
    cents: int = 0
    accounts: list[dict] = field(default_factory=list)


def _columns(line: list[list]) -> list[float]:
    left = {word[3]: word[0] for word in reversed(line)}
    # The longest amounts begin well to the left of their heading.
    return [*(left[name] - 4 for name in ("Vendor", "Check", "Description", "Void", "Account", "F-A-O-P")), left["Total"] - 45]


def _amount(cell: str) -> int | None:
    """"$ 597.98", or "$ -" for nothing."""
    bare = cell.replace(" ", "")
    return 0 if bare == "$-" else cents_in(bare)


def _read_row(cells: list[str], payments: list[Payment]) -> None:
    day, vendor, number, description, void, _, code, amount = cells
    if DAY.fullmatch(day):
        payments.append(Payment(
            parse_date(day, "The report has a date that cannot be read: {value}"), number.rstrip("*"), vendor, description, void == "Y",
        ))
    elif day or not payments:
        return
    else:
        payments[-1].vendor = f"{payments[-1].vendor} {vendor}".strip()
        payments[-1].description = f"{payments[-1].description} {description}".strip()
    if (cents := _amount(amount)) is not None:
        payments[-1].cents += cents
        if cents:
            payments[-1].accounts.append({"code": code.rstrip("-"), "cents": cents})


def read_payments(pages: list[list[list]]) -> list[Payment]:
    """Every payment of the register, which may be part of a longer file such as a packet."""
    payments: list[Payment] = []
    printed: list[int] = []
    for words in pages:
        columns: list[float] = []
        for line in lines_of(words):
            said = text_of(line)
            if said == _HEADINGS:
                columns = _columns(line)
            elif not columns:
                continue
            elif said.startswith("Report Version"):
                break
            elif said.startswith("Total For Selected Checks"):
                printed.append(_amount(said.removeprefix("Total For Selected Checks")) or 0)
                break
            elif said.startswith("Total For Check"):
                _require_total(payments, _amount(cells_of(line, columns)[-1]))
            else:
                _read_row(cells_of(line, columns), payments)
    if not payments:
        raise Refusal(NOT_ONE)
    _require_sum(payments, printed)
    return _by_number_and_day(payments)


def _by_number_and_day(payments: list[Payment]) -> list[Payment]:
    """Electronic payments of one day can have one number. They count as one payment."""
    kept: dict[tuple[str, date], Payment] = {}
    for payment in payments:
        first = kept.setdefault((payment.number.lower(), payment.day), payment)
        if first is not payment:
            first.cents += payment.cents
            first.accounts += payment.accounts
            first.voided = first.voided and payment.voided
    return list(kept.values())


def _require_total(payments: list[Payment], printed: int | None) -> None:
    if payments and printed is not None and payments[-1].cents != printed:
        last = payments[-1]
        raise Refusal(f"Check {last.number} adds up to {format_cents(last.cents)}, but the report prints {format_cents(printed)}. Nothing was imported.")


def _require_sum(payments: list[Payment], printed: list[int]) -> None:
    if not printed:
        raise Refusal("The last page of the report, with its total, is missing. Nothing was imported.")
    read = sum(payment.cents for payment in payments)
    if read != sum(printed):
        raise Refusal(f"The payments add up to {format_cents(read)}, but the report prints {format_cents(sum(printed))}. Nothing was imported.")
