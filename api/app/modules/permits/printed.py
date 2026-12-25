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

"""How dates, times and payment are worded on printed permit papers."""
from __future__ import annotations

from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from ...pdf.lists import has_typed_list, typed_html
from ...pdf.ua import esc_lines


def day_text(value: str | date | None) -> str:
    """December 24, 2026, for a day or for text that holds one. Other text is returned as it is; nothing gives ""."""
    if not value:
        return ""
    try:
        day = date.fromisoformat(value) if isinstance(value, str) else value
    except ValueError:
        return str(value)
    return f"{day:%B} {day.day}, {day.year}"


def clock_text(value: time) -> str:
    """6:30 PM"""
    return f"{value.hour % 12 or 12}:{value:%M %p}"


def moment_text(value: str | None, zone: ZoneInfo) -> str:
    """December 24, 2026 at 1:23 PM in the city, for an ISO timestamp. Nothing gives ""."""
    if not value:
        return ""
    local = datetime.fromisoformat(value).astimezone(zone)
    return f"{day_text(local.date())} at {clock_text(local.time())}"


def local_day_text(value: str | None, zone: ZoneInfo) -> str:
    """The day in the city of an ISO timestamp. Nothing gives ""."""
    return day_text(datetime.fromisoformat(value).astimezone(zone).date()) if value else ""


def money_was_received(summary: dict) -> bool:
    """Whether any fee or escrow money came in, also if it was given back since."""
    return summary["payments_cents"] + summary["refunds_cents"] + summary["escrow_deposited_cents"] > 0


def payment_text(permit: dict) -> str:
    """Whether the permit is paid, from its ledger: ``payment_status`` stays "unpaid" until nothing is owed."""
    summary = permit["fee_summary"]
    if permit["payment_status"] == "refunded":
        return "Refunded"
    received = summary["payments_cents"] + summary["escrow_deposited_cents"] > 0
    if summary["balance_due_cents"] + summary["escrow_due_cents"] > 0:
        return "Partly paid" if received else "Unpaid"
    if received or permit["payment_status"] == "paid":
        return "Paid"
    if summary["waivers_cents"] or permit["payment_status"] == "waived":
        return "Waived"
    return "No fee recorded"


def answer_text(answer: object) -> str:
    """An answer as it is printed. Zero is an answer; nothing gives a dash."""
    return "—" if answer is None or answer == "" else str(answer)


def after_dash(notes: str) -> str:
    """Notes that end a line of a list: a typed list of their own goes under it."""
    return typed_html(notes) if has_typed_list(notes) else esc_lines(notes)


def code_words(code: object) -> str:
    """A stored status or result as words: "in_progress" prints as "in progress". Screen readers say the underscore."""
    return str(code or "").replace("_", " ")
