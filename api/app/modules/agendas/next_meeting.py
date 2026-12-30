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

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from ...audit import record_audit
from ...bounded_types import RequiredText
from ...civic_time import city_today
from ...dates import add_months, long_date
from ...db import pool
from ...rows import Conn, Row
from ...words import counted
from . import queries
from .finality import final_category_names, require_agenda_not_finalized
from .helpers import get_staff_user, load_preferences, log_agenda_event, touch_agenda
from .services import require_configured_body
from .starting import ITEM_TEXTS, first_category, with_rental_warning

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


def _suggested_day(last: date, today: date) -> date:
    day = same_weekday_next_month(last)
    while day < today:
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


@router.get("/next-meeting")
def suggest_next_meeting(body: Annotated[str, Query(max_length=200)], _: dict = Depends(get_staff_user)):
    """What the next agenda of a board could start with. ``last`` is null for a board without a published meeting."""
    with pool.connection() as conn:
        recent = queries.recent_meetings(conn, body.strip(), _LOOK_BACK)
        if not recent:
            return {"last": None}
        last, today = recent[0], city_today(conn)
        draft = queries.next_draft(conn, body.strip(), max(last["meeting_date"], today - timedelta(days=1)), final_category_names(conn))
        day = draft["meeting_date"] if draft else _suggested_day(last["meeting_date"], today)
        with_items = [m for m in recent if m["item_count"]][:2]
        items = [queries.agenda_items(conn, m["id"]) for m in with_items]
    # Only the latest meeting that was held: older minutes were dealt with some other way.
    held = next((m for m in recent if m["meeting_date"] <= today), None)
    waiting = held if held and held["minutes_status"] != "approved" and held["has_minutes"] and not held["minutes_sent"] else None
    return {
        "last": {"id": last["id"], "title": last["title"], "meeting_date": str(last["meeting_date"])},
        "title": draft["title"] if draft else _title_for(last["title"], last["meeting_date"], day),
        "meeting_date": str(day),
        "meeting_time": (draft["meeting_time"] if draft else "") or last["meeting_time"],
        "draft": {"id": draft["id"], "title": draft["title"], "item_count": draft["item_count"]} if draft else None,
        "items": _standing(items[0], items[1] if len(items) > 1 else []) if items else [],
        "minutes": {"id": waiting["id"], "title": waiting["title"], "meeting_date": str(waiting["meeting_date"])} if waiting else None,
    }


class NextMeetingIn(BaseModel):
    body: RequiredText = Field(..., max_length=500)
    title: RequiredText = Field(..., max_length=500)
    meeting_date: date
    meeting_time: str = Field(default="", max_length=64)
    item_ids: list[int] = Field(default_factory=list, max_length=500)
    # An empty agenda that is already there for that meeting.
    agenda_id: int | None = None


def _use_empty_draft(conn: Conn, agenda_id: int, body: NextMeetingIn) -> None:
    require_agenda_not_finalized(conn, agenda_id)
    draft = queries.agenda_details(conn, agenda_id)
    if not draft or draft["body"] != body.body:
        raise HTTPException(status_code=400, detail="That agenda belongs to another governing body.")
    if queries.agenda_items(conn, agenda_id):
        raise HTTPException(status_code=409, detail="That agenda has items by now. Open it to go on with it.")
    queries.update_agenda(conn, agenda_id, {"title": body.title, "meeting_date": body.meeting_date, "meeting_time": body.meeting_time.strip()})


@router.post("/next-meeting", status_code=201)
def start_next_meeting(body: NextMeetingIn, user: dict = Depends(get_staff_user)):
    """Make the agenda, or fill the empty one that is there, with copies of the chosen items. Files stay behind."""
    with pool.connection() as conn, conn.transaction():
        prefs = load_preferences(conn)
        require_configured_body(prefs, body.body)
        agenda_id = body.agenda_id
        if agenda_id is not None:
            _use_empty_draft(conn, agenda_id, body)
        else:
            agenda_id = queries.insert_agenda(conn, {
                "title": body.title, "body": body.body, "meeting_date": body.meeting_date, "meeting_time": body.meeting_time.strip(),
                "status": first_category(prefs), "created_by": user["id"],
            })["id"]
            log_agenda_event(conn, agenda_id, "created", user["username"])
        items = queries.items_of_body(conn, body.body, body.item_ids)
        if len(items) != len(set(body.item_ids)):
            raise HTTPException(status_code=404, detail="An item to bring over is no longer there. Close this and start again.")
        for position, item in enumerate(items, start=1):
            queries.insert_item(conn, {"agenda_id": agenda_id, "position": position, **{name: item[name] for name in ITEM_TEXTS}})
        touch_agenda(conn, agenda_id)
        record_audit(
            user["username"], "agenda.next_meeting_started", "agendas", agenda_id,
            f"Started agenda '{body.title}' with {counted(len(items), 'item')} of earlier meetings", conn=conn,
        )
        return with_rental_warning(conn, agenda_id, body.meeting_date, body.meeting_time)
