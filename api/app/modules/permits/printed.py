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

from datetime import date, time

from ...dates import in_words
from ...pdf.lists import has_typed_list, typed_html
from ...pdf.ua import esc_lines
from ...words import words_for


def clock_text(value: time) -> str:
    """18:30"""
    return f"{value:%H:%M}"


def money_was_received(summary: dict) -> bool:
    """Whether any fee or escrow money came in, also if it was given back since."""
    return summary["payments_cents"] + summary["refunds_cents"] + summary["escrow_deposited_cents"] > 0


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
        return f"{day} ({words_for('compliance_result', result)})"
    return "Not yet inspected" if result == "pending" else f"{words_for('compliance_result', result)} (date not recorded)"


def overdue_text(due: date | None, today: date) -> str:
    """A sentence, with a space before it, when the next inspection's day has passed. Otherwise ""."""
    if not due or due >= today:
        return ""
    return f" The next inspection was due {in_words(due)} and is overdue."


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
