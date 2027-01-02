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

"""What is spent and left of an approval, how near its limit it is, and the question before going past it."""

from datetime import date

from ...db.rows import Row
from ...saving.ask_first import ask_first
from ...values.dates import long_date
from ...values.money import format_cents

# Each approval with the limit that holds now. Exactly the limit is not over it, and 80% is near it.
WITH_TOTALS = """
    SELECT a.id, a.purpose, a.vendor, a.account_code, a.code, a.ends_on, a.status, first.decided_on AS approved_on,
           now.decided_on, now.reference, now.limit_cents, now.month_limit_cents, now.quarter_limit_cents, used.spent_cents, used.invoice_count,
           now.limit_cents - used.spent_cents AS left_cents, used.spent_cents * 100 / now.limit_cents AS percent,
           CASE WHEN now.limit_cents IS NULL THEN 'no_limit'
                WHEN used.spent_cents > now.limit_cents THEN 'over'
                WHEN used.spent_cents * 100 >= now.limit_cents * 80 THEN 'near'
                ELSE 'within' END AS level
    FROM spending_approvals a
    JOIN LATERAL (SELECT decided_on FROM spending_decisions d WHERE d.approval_id = a.id ORDER BY d.id LIMIT 1) first ON TRUE
    JOIN LATERAL (SELECT decided_on, reference, limit_cents, month_limit_cents, quarter_limit_cents FROM spending_decisions d
                  WHERE d.approval_id = a.id ORDER BY d.id DESC LIMIT 1) now ON TRUE
    JOIN LATERAL (SELECT COALESCE(SUM(i.amount_cents), 0)::bigint AS spent_cents, COUNT(*) AS invoice_count
                  FROM spending_invoices i WHERE i.approval_id = a.id) used ON TRUE
"""


def has_ended(approval: Row, today: date) -> bool:
    """Its last day still counts."""
    return approval["ends_on"] is not None and approval["ends_on"] < today


def past_shorter_limits(approval: Row, day: date, in_month: int, in_quarter: int) -> list[str]:
    """What to say when the month or the quarter of this day has more than was approved for one. The amounts are with the invoice."""
    return [
        f"With it, {format_cents(spent)} is spent in the {period} of {long_date(day)}: the limit for one {period} is {format_cents(limit)}."
        for period, spent, limit in (("month", in_month, approval["month_limit_cents"]), ("quarter", in_quarter, approval["quarter_limit_cents"]))
        if limit is not None and spent > limit
    ]


def ask_to_go_past(approval: Row, number: str, today: date, past: list[str]) -> str:
    """Ask before an invoice goes past a limit or the last day. `approval` is as it is with the invoice, and `past` has what
    `past_shorter_limits` says of it. Answers the reason.
    """
    because = [*past]
    if approval["level"] == "over":
        because.append(
            f"With it, {format_cents(approval['spent_cents'])} is spent of {format_cents(approval['limit_cents'])}: "
            f"{format_cents(-approval['left_cents'])} more than was approved.",
        )
    if has_ended(approval, today):
        because.append(f"The approval ended on {long_date(approval['ends_on'])}.")
    if not because:
        return ""
    return ask_first(
        "past_approval", f"Add invoice {number} to “{approval['purpose']}” anyway?",
        because=[*because, "If the council has approved more, cancel and record that decision first."],
        button="Add Invoice", danger=True, reason="Why it is added anyway",
    )
