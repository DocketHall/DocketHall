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

"""Reads the Claims History report of CTAS, the accounting program of many small Minnesota cities.

The report is a PDF whose columns are only places on the page. A claim starts on the line with its date. Lines without one
go on with its texts, or give a further account that it is charged to. Nothing is guessed: what does not add up to the
total that the report prints is refused.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date

from ...refusals import Refusal
from ...values.dates import parse_date
from ...values.money import format_cents, read_signed_cents

TITLE = "Claims History"
_MONEY = re.compile(r"-?\$?\(?-?\$?[\d,]+\.\d\d\)?")
_DAY = re.compile(r"\d{1,2}/\d{1,2}/\d{4}")
# Words this close in height are on one line.
_SAME_LINE = 3.0
NOT_ONE = "This is not a Claims History report of CTAS. Save that report as a PDF and choose it here."


@dataclass
class Claim:
    day: date
    number: str
    vendor: str
    description: str
    check_number: str
    approved: bool
    cents: int
    voided: bool = False
    accounts: list[dict] = field(default_factory=list)


def _cents(text: str) -> int | None:
    """Below zero is written -$5.00 or ($5.00)."""
    if not _MONEY.fullmatch(text):
        return None
    amount = text.strip("-$()")
    return read_signed_cents(amount if len(amount) + text.startswith("$") == len(text) else f"-{amount}")


def _lines(words: list[list]) -> list[list[list]]:
    """The words of a page by line, each from left to right."""
    lines: list[list[list]] = []
    for word in sorted(words, key=lambda w: (w[1], w[0])):
        if lines and word[1] - lines[-1][0][1] <= _SAME_LINE:
            lines[-1].append(word)
        else:
            lines.append([word])
    return [sorted(line) for line in lines]


def _text(words: list[list]) -> str:
    return " ".join(word[3] for word in words)


def _columns(line: list[list]) -> list[float] | None:
    """Where each column begins, from the line of headings. None for another line."""
    if _text(line) != "Date Vendor Description Claim # Check # Approved Total Account # Detail":
        return None
    left = {word[3]: word[0] for word in reversed(line)}
    approved = next(word for word in line if word[3] == "Approved")
    # "Yes" stands a little to the left of its heading, and the amounts end under theirs.
    return [left["Vendor"] - 4, left["Description"] - 4, left["Claim"] - 4, left["Check"] - 4, approved[0] - 10, approved[2], left["Account"] - 4]


def _cells(line: list[list], columns: list[float]) -> list[str]:
    cells: list[list[list]] = [[] for _ in range(len(columns) + 1)]
    for word in line:
        cells[sum(1 for start in columns if word[0] >= start)].append(word)
    return [_text(cell) for cell in cells]


def _charged(cell: str) -> dict | None:
    """The account and its share, which the last two columns give together."""
    code, _, amount = cell.rpartition(" ")
    cents = _cents(amount)
    return {"code": code, "cents": cents} if code and cents is not None else None


def _read_row(line: list[list], columns: list[float], claims: list[Claim]) -> None:
    day, vendor, description, number, check, approved, total, charged = _cells(line, columns)
    if _DAY.fullmatch(day):
        cents = _cents(total)
        if cents is None or not number:
            raise Refusal(f"The claim of {day} for “{vendor}” has no number or no total that can be read.")
        claims.append(Claim(
            parse_date(day, "The report has a date that cannot be read: {value}"), number.rstrip("*"), vendor, description, check.rstrip("*"), approved == "Yes", cents,
        ))
    elif day or not claims:
        return
    else:
        claims[-1].vendor = f"{claims[-1].vendor} {vendor}".strip()
        claims[-1].description = f"{claims[-1].description} {description}".strip()
        claims[-1].check_number += check.rstrip("*")
    if account := _charged(charged):
        claims[-1].accounts.append(account)


def read_claims(pages: list[list[list]]) -> list[Claim]:
    """Every claim of the report, which may be part of a longer file such as a packet."""
    claims: list[Claim] = []
    printed: list[int] = []
    for words in pages:
        columns: list[float] | None = None
        lines = _lines(words)
        if not any(TITLE in _text(line) for line in lines[:4]):
            continue
        for line in lines:
            said = _text(line)
            if said.startswith("Total For Selected Claims"):
                if (total := _cents(line[-1][3])) is not None:
                    printed.append(total)
                break
            if said.startswith("Report Last Updated"):
                break
            if columns:
                _read_row(line, columns, claims)
            else:
                columns = _columns(line)
    if not claims:
        raise Refusal(NOT_ONE)
    _require_sums(claims, printed)
    return claims


def _require_sums(claims: list[Claim], printed: list[int]) -> None:
    charged = 0
    for claim in claims:
        if not claim.cents and "VOID" in claim.description:
            # The report still has what it was charged to before, and counts that in the total at its end.
            charged += sum(account["cents"] for account in claim.accounts)
            claim.voided, claim.accounts = True, []
        if claim.accounts and sum(account["cents"] for account in claim.accounts) != claim.cents:
            raise Refusal(f"Claim {claim.number} is {format_cents(claim.cents)}, but its accounts add up to something else. Nothing was imported.")
        charged += claim.cents
    numbers = Counter(claim.number for claim in claims)
    if twice := [number for number, times in numbers.items() if times > 1]:
        raise Refusal(f"These claims are in the file more than once: {', '.join(twice[:10])}. Nothing was imported.")
    if not printed:
        raise Refusal("The last page of the report, with its total, is missing. Nothing was imported.")
    if charged != sum(printed):
        raise Refusal(f"The claims add up to {format_cents(charged)}, but the report prints {format_cents(sum(printed))}. Nothing was imported.")
