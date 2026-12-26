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

"""What the person who reported something is told about each status: a headline, a plain sentence and what to do next."""

from __future__ import annotations

_WAIT = "You do not need to do anything now. We will email you when its status changes."

# status: (headline, what happened to "your complaint CMP-1", what to do next)
_COMPLAINT = {
    "submitted": ("Received", "The city has {it}. It is waiting for review.", _WAIT),
    "investigating": ("Under Investigation", "City staff are looking into {it}.", _WAIT),
    "informal_resolution": ("Being Settled Informally", "City staff are trying to settle {it} without a formal notice.", _WAIT),
    "notice_of_violation": (
        "Notice of Violation Issued",
        "The city has issued a Notice of Violation about {it}. The notice says what must be corrected, and by when.", _WAIT,
    ),
    "hearing_requested": ("Hearing Requested", "A hearing has been requested about {it}.", _WAIT),
    "council_review": ("Under Council Review", "The city's council or board is reviewing {it}.", _WAIT),
    "resolved": ("Resolved", "The city has resolved {it} and closed it.", "If the problem comes back, send a new complaint or contact City Hall."),
    "dismissed": ("Closed", "The city has closed {it} without further action.", "Contact City Hall if you have questions."),
}

_WORK_ORDER = {
    "in_progress": ("Work Has Started", "The city has started work on {it}.", "You do not need to do anything. We will email you when it is done."),
    "completed": ("Completed", "The city has finished the work for {it}.", "If the problem is still there, contact City Hall."),
    "cancelled": ("Cancelled", "The city has cancelled {it}.", "If the problem is still there, send a new request or contact City Hall."),
}


def _message(news: tuple[str, str, str], it: str, notes: str) -> tuple[str, str]:
    headline, happened, next_step = news
    return headline, "\n\n".join(part for part in (happened.format(it=it), notes.strip(), next_step) if part)


def complaint_news(status: str, number: str, resolution: str) -> tuple[str, str]:
    """The headline and text about a complaint that has this status now."""
    return _message(_COMPLAINT[status], f"your complaint {number}", resolution)


def work_order_news(status: str, number: str, notes: str) -> tuple[str, str]:
    """The headline and text about a 311 request whose work has started or ended."""
    return _message(_WORK_ORDER[status], f"311 service request {number}", notes)
