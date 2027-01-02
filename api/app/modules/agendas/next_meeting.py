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

"""Starting a board's next agenda from its last meeting: the date, and the items that come back every time."""
import calendar
import re
from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from ...audit import record_audit
from ...refusals import NotFound
from ...values.bounded_types import RequiredText, TypedDay
from ...values.civic_time import city_today
from ...values.dates import add_months, long_date
from ...db import pool
from ...db.rows import Row
from ...text.words import counted
from . import queries
from .helpers import load_preferences, log_agenda_event
from .own_boards import get_board_worker, require_board
from .services import ask_about_meeting_day, require_clock_time, require_configured_body
from .starting import ITEM_TEXTS, first_category, with_rental_warning
from .staff_answers import AgendaDetailOut, NextMeetingOut

router = APIRouter()

_LOOK_BACK = 12
# Items that most meetings have, for a board with only one meeting to go by.
_ROUTINE = re.compile(
    r"call to order|roll call|pledge|approv\w* (of )?(the )?(agenda|minutes)|public (comment|forum)|open forum|reports?$|announcements|adjourn",
    re.IGNORECASE,
)


def same_weekday_next_month(day: date) -> date:
    """The second Tuesday after a second Tuesday. A fifth one becomes the last when the month has only four."""
    first = add_months(day.replace(day=1), 1)
    found = first + timedelta(days=(day.weekday() - first.weekday()) % 7 + 7 * ((day.day - 1) // 7))
    return found if found.month == first.month else found - timedelta(days=7)


def _suggested_day(last: date, today: date, taken: set[date]) -> date:
    """The first of the coming monthly days that has no agenda yet."""
    day = same_weekday_next_month(last)
    while day < today or day in taken:
        day = same_weekday_next_month(day)
    return day


def _title_for(title: str, was: date, day: date) -> str:
    """The last title, with the new date where the old one was written in it."""
    for write in (str, long_date, lambda d: f"{calendar.month_name[d.month]} {d.day}, {d.year}"):
        title = title.replace(write(was), write(day))
    return title


def _standing(items: list[Row], before: list[Row]) -> list[dict]:
    """The items of the last meeting, and whether each looks like one that comes back every time."""
    earlier = {i["title"].strip().lower() for i in before}
    return [
        {"id": i["id"], "title": i["title"], "section": i["section"],
         "standing": i["title"].strip().lower() in earlier or bool(_ROUTINE.search(i["title"]))}
        for i in items
    ]


@router.get("/next-meeting", response_model=NextMeetingOut, response_model_exclude_unset=True)
def suggest_next_meeting(body: Annotated[str, Query(max_length=200)], user: dict = Depends(get_board_worker)):
    """What a new agenda of a board could start with. A board without a published meeting gets only the city's usual time."""
    require_board(user, body)
    with pool.connection() as conn:
        recent = queries.recent_meetings(conn, body.strip(), _LOOK_BACK)
        if not recent:
            usual = load_preferences(conn)["meeting_time"]
            return {"title": "", "meeting_date": "", "meeting_time": usual, "items_from": "", "items": [], "minutes": None}
        last, today = recent[0], city_today(conn)
        day = _suggested_day(last["meeting_date"], today, queries.meeting_days(conn, body.strip()))
        with_items = [m for m in recent if m["item_count"]][:2]
        items = [queries.agenda_items(conn, m["id"]) for m in with_items]
    # Only the latest meeting that was held: older minutes were dealt with some other way.
    held = next((m for m in recent if m["meeting_date"] <= today), None)
    waiting = held if held and held["minutes_status"] != "approved" and held["has_minutes"] and not held["minutes_sent"] else None
    return {
        "title": _title_for(last["title"], last["meeting_date"], day),
        "meeting_date": str(day),
        "meeting_time": last["meeting_time"],
        "items_from": with_items[0]["title"] if with_items else "",
        "items": _standing(items[0], items[1] if len(items) > 1 else []) if items else [],
        "minutes": {"id": waiting["id"], "title": waiting["title"], "meeting_date": str(waiting["meeting_date"])} if waiting else None,
    }


class NextMeetingIn(BaseModel):
    body: RequiredText = Field(..., max_length=500)
    title: RequiredText = Field(..., max_length=500)
    meeting_date: TypedDay
    meeting_time: str = Field(default="", max_length=64)
    item_ids: list[int] = Field(default_factory=list, max_length=500)


@router.post("/next-meeting", status_code=201, response_model=AgendaDetailOut, response_model_exclude_unset=True)
def start_next_meeting(body: NextMeetingIn, user: dict = Depends(get_board_worker)):
    """Make the agenda with copies of the chosen items. Files stay behind."""
    require_board(user, body.body)
    with pool.connection() as conn, conn.transaction():
        prefs = load_preferences(conn)
        require_configured_body(prefs, body.body)
        require_clock_time(body.meeting_time.strip())
        ask_about_meeting_day(conn, body.meeting_date)
        agenda_id = queries.insert_agenda(conn, {
            "title": body.title, "body": body.body, "meeting_date": body.meeting_date, "meeting_time": body.meeting_time.strip(),
            "status": first_category(prefs), "created_by": user["id"],
        })["id"]
        log_agenda_event(conn, agenda_id, "created", user["username"])
        items = queries.items_of_body(conn, body.body, body.item_ids)
        if len(items) != len(set(body.item_ids)):
            raise NotFound("An item to bring over is no longer there. Close this and start again.")
        for position, item in enumerate(items, start=1):
            queries.insert_item(conn, {"agenda_id": agenda_id, "position": position, **{name: item[name] for name in ITEM_TEXTS}})
        record_audit(
            user["username"], "agenda.next_meeting_started", "agendas", agenda_id,
            f"Started agenda '{body.title}' with {counted(len(items), 'item')} of earlier meetings", conn=conn,
        )
        return with_rental_warning(conn, agenda_id, body.meeting_date, body.meeting_time)
