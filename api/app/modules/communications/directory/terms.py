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
"""Terms on a board that end soon or have ended, for the roster and the notification bell."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Literal

from ....db.rows import Row
from ....registry.notification_items import ActionItem, Bell
from ....values.civic_time import city_today
from ....values.dates import in_words
from . import queries

TermState = Literal["", "ending", "ended"]

# Time enough to ask the member, look for somebody else and have the council appoint them.
DAYS_AHEAD = 60


def term_state(seat: Row, today: date) -> TermState:
    """The last day is still part of the term. Nobody's term ends in a vacant seat."""
    end = seat["term_end"]
    if not end or seat["is_vacant"] or end > today + timedelta(days=DAYS_AHEAD):
        return ""
    return "ended" if end < today else "ending"


def term_items(bell: Bell) -> list[ActionItem]:
    """One item when the end comes near and another when it has passed. Each names the day, so a new term gets its own."""
    today = city_today(bell.cur.connection)
    items: list[ActionItem] = []
    for seat in queries.terms_ending_by(bell, today + timedelta(days=DAYS_AHEAD)):
        ended = term_state(seat, today) == "ended"
        end = seat["term_end"]
        items.append({
            "key": f"board-term-{'ended' if ended else 'ending'}-{seat['id']}-{end.isoformat()}",
            "category": "directory",
            "badge": "Term Ended" if ended else "Term Ends Soon",
            "severity": "standard",
            "title": f"{seat['board_name']}: {seat['member_name']}",
            "detail": f"The term {'ended' if ended else 'ends'} on {in_words(end)}. Enter the new term, or who takes the seat.",
            "route": f"#directory-manage/boards?edit=board-{seat['id']}",
            "created_at": (end + timedelta(days=1) if ended else end - timedelta(days=DAYS_AHEAD)).isoformat(),
        })
    return items
