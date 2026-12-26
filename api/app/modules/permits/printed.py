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

from ...dates import date_and_time, long_date
from ...pdf.lists import has_typed_list, typed_html
from ...pdf.ua import esc_lines


def day_text(value: str | date | None) -> str:
    """24 Dec 2026, for a day or for text that holds one. Other text is returned as it is; nothing gives ""."""
    if not value:
        return ""
    try:
        day = date.fromisoformat(value) if isinstance(value, str) else value
    except ValueError:
        return str(value)
    return long_date(day)


def clock_text(value: time) -> str:
    """18:30"""
    return f"{value:%H:%M}"


def moment_text(value: str | None, zone: ZoneInfo) -> str:
    """24 Dec 2026, 13:23 in the city, for an ISO timestamp. Nothing gives ""."""
    if not value:
        return ""
    return date_and_time(datetime.fromisoformat(value).astimezone(zone))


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
    if summary["not_collected_cents"]:
        return "Partly paid, the rest is not collected" if received else "Not collected"
    if received or permit["payment_status"] == "paid":
        return "Paid"
    if summary["waivers_cents"] or permit["payment_status"] == "waived":
        return "Waived"
    return "No fee recorded"


def answer_text(answer: object) -> str:
    """An answer as it is printed. Zero is an answer; nothing is said in words, as a screen reader says a dash as "em dash"."""
    return "Not given" if answer is None or answer == "" else str(answer)


def pair_text(first: object, second: object, names: tuple[str, str], lacking: str = "not recorded") -> str:
    """Two facts under one label, such as a parcel and its owner. A missing one is named, to be clear when heard."""
    if not first and not second:
        return lacking.capitalize()
    return f"{first or f'{names[0]} {lacking}'} / {second or f'{names[1]} {lacking}'}"


def contractor_text(name: object, license_number: object) -> str:
    """The contractor and their license."""
    if not name and not license_number:
        return "None listed"
    licensed = f"License: {license_number}" if license_number else "license number not recorded"
    return f"{name or 'Name not recorded'} ({licensed})"


def agent_text(name: object, phone: object) -> str:
    """A property's local agent and their phone number."""
    if not name and not phone:
        return "None listed"
    return f"{name or 'Name not recorded'} ({phone or 'phone not recorded'})"


def last_inspection_text(day: str, result: str) -> str:
    """The day and result of a compliance program's last inspection."""
    if day:
        return f"{day} ({result.title()})"
    return "Not yet inspected" if result == "pending" else f"{result.title()} (date not recorded)"


def overdue_text(due: date | None, today: date) -> str:
    """A sentence, with a space before it, when the next inspection's day has passed. Otherwise ""."""
    if not due or due >= today:
        return ""
    return f" The next inspection was due {day_text(due)} and is overdue."


def noted_list_html(lines: list[tuple[str, str]]) -> str:
    """A list of facts, each as HTML with the notes typed about it.

    Notes that hold a list or paragraphs of their own come under their line, outside the list. Inside it, a screen
    reader would read the words after the typed list before it.
    """
    parts = []
    in_list = False
    for fact, notes in lines:
        listed = has_typed_list(notes)
        more = ", with these notes:" if listed else f" — {esc_lines(notes)}" if notes else ""
        parts.append(f"{'' if in_list else '<ul>'}<li>{fact}{more}</li>")
        in_list = not listed
        if listed:
            parts.append(f"</ul>{typed_html(notes)}")
    return "".join(parts) + ("</ul>" if in_list else "")


def code_words(code: object) -> str:
    """A stored status or result as words: "in_progress" prints as "in progress". Screen readers say the underscore."""
    return str(code or "").replace("_", " ")
