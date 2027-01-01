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

"""What each account has been billed for already, so that no upload of meter readings bills the same usage twice."""
from __future__ import annotations

import re
from collections.abc import Iterable
from typing import NamedTuple

from ...values.dates import dates_in, iso_date
from ...db.rows import Conn

_SERVICE_PERIOD = re.compile(r"From:(.*?)To:(.*)")

Period = tuple[str, str]


class Usage(NamedTuple):
    """What one statement is for."""

    meters: frozenset[str]  # empty when none is named
    period: Period | None
    undated: str  # tells apart rows that give no service dates; "" when there is nothing to tell them apart by


def _period(start: str | None, end: str | None) -> Period | None:
    """These dates as YYYY-MM-DD. One date alone stands for both."""
    start, end = iso_date(start), iso_date(end)
    return (start or end, end or start) if start or end else None


def usage_of_row(row: dict, readings: tuple[float, float], used: float) -> Usage:
    """What a row of an upload asks to bill. Raises ValueError for dates that cannot be a service period."""
    try:
        period = _period(
            row.get("service_period_from") or row.get("prev_date") or "", row.get("service_period_to") or row.get("cur_date") or ""
        )
    except ValueError:
        raise ValueError("Invalid service dates; expected YYYY-MM-DD or MM/DD/YYYY") from None
    if period and period[0] > period[1]:
        raise ValueError("The service period ends before it starts")
    meter = (row.get("meter_id") or "").upper()
    told_apart_by = (row.get("billing_date") or "", row.get("due_date") or "", *readings)
    undated = "" if period or not any(told_apart_by) else "|".join(str(part) for part in (*told_apart_by, used))
    return Usage(frozenset({meter} - {""}), period, undated)


def _usage_of_bill(meta: dict) -> Usage:
    """What a saved statement was for. Dates typed as free text count as none."""
    readings = [r for r in meta.get("meter_readings") or [] if isinstance(r, dict)]
    written = _SERVICE_PERIOD.match(meta.get("service_period") or "")
    try:
        if written:
            period = _period(*written.groups())
        else:
            starts = [iso_date(r.get("prev_date")) for r in readings]
            ends = [iso_date(r.get("cur_date")) for r in readings]
            period = _period(min(starts, default=""), max(ends, default=""))
    except ValueError:
        period = None
    meters = frozenset(str(r.get("meter_id") or "").strip().upper() for r in readings) - {""}
    return Usage(meters, period, meta.get("undated_usage") or "")


def same_usage(one: Usage, other: Usage) -> bool:
    """Whether both would charge for some of the same usage. A period may start on the day the last one ended."""
    if one.meters and other.meters and not one.meters & other.meters:
        return False  # two meters on one account
    if one.period and other.period:
        (start, end), (other_start, other_end) = one.period, other.period
        return end == other_end or (start < other_end and other_start < end)
    return bool(one.undated) and one.undated == other.undated


class BilledUsage:
    """The statements of the accounts in one upload, with those the upload adds. Lock the accounts first."""

    def __init__(self, conn: Conn, account_numbers: Iterable[str | None]) -> None:
        self._billed: dict[str, list[tuple[str, Usage]]] = {}
        numbers = sorted({(n or "").strip().upper() for n in account_numbers})
        # A bill that was waived or refunded in full asks for nothing, so its usage may be billed again.
        rows = conn.execute(
            "SELECT reference_number, account_number, statement_meta FROM municipal_bills JOIN utility_statements ON bill_id = id "
            # By the number, not the account: a statement can be for a number whose account this upload is about to make.
            "WHERE bill_type = 'utility' "
            "AND UPPER(account_number) = ANY(%s) AND payment_status NOT IN ('waived', 'refunded') ORDER BY id",
            (numbers,),
        ).fetchall()
        for r in rows:
            self.add(r["account_number"].upper(), r["reference_number"], _usage_of_bill(r["statement_meta"] or {}))

    def add(self, account_number: str, reference_number: str, usage: Usage) -> None:
        self._billed.setdefault(account_number, []).append((reference_number, usage))

    def refuse_second_bill(self, account_number: str, usage: Usage) -> None:
        """Raises ValueError when the account has a statement for the same usage."""
        for reference_number, billed in self._billed.get(account_number, []):
            if same_usage(usage, billed):
                when = f" for {billed.period[0]} to {billed.period[1]}" if billed.period else ""
                raise ValueError(
                    f"Not billed again: bill {reference_number} already covers this usage{when}. "
                    "To replace that bill, delete or waive it first."
                )


def service_period(first: str | None, last: str | None) -> str:
    """The days a statement covers, as they are stored with it. Raises ValueError."""
    period = _period(first, last)
    return f"From: {period[0]} To: {period[1]}" if period else ""


def statement_description(period: str) -> str:
    """What a statement is called on the bill, in lists and in emails."""
    return f"Utility Statement ({dates_in(period)})" if period else "Utility Statement"
