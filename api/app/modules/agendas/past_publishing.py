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

"""Publishing many imported meetings at once.

Staff are asked once for all of them, and nobody is emailed: these meetings are long over. Each meeting is saved by
itself, so that one that cannot be published does not hold back the others. A name or heading that looks like a closed
meeting is pointed out before, because what the public has read cannot be taken back.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Response

from ...answers.paging import Limit, Offset, PAGE_SIZE, cut_page
from ...audit import record_audit
from ...auth.config import require_not_demo_mode
from ...db import pool
from ...db.rows import Conn, Row
from ...refusals import NotFound, Refusal
from ...saving.ask_first import ask_first
from ...text.words import counted
from ...values.civic_time import city_today
from ...values.dates import in_words
from ...values.field_errors import error_text
from . import past_meeting_queries, queries
from .file_names import HEADING, looks_closed
from .finality import final_category_names
from .helpers import get_staff_user
from .models import PublishPastMeetingsIn
from .publishing import finalize_agenda
from .staff_answers import PastMeetingWaitingOut, PastMeetingsPublishedOut

router = APIRouter()


def _may_be_closed(meeting: Row) -> bool:
    names = (meeting["title"], meeting["uploaded_packet_name"], meeting["uploaded_minutes_name"], *meeting["attachments"])
    return any(map(looks_closed, names)) or looks_closed(meeting["packet_heading"]) or looks_closed(meeting["minutes_heading"])


# An agenda names a few offices to call. More numbers than this are often a list of people, such as those who wait for a boat slip.
_MANY_NUMBERS = 10


def _may_list_people(meeting: Row) -> bool:
    return meeting["phone_numbers"] >= _MANY_NUMBERS


def _waiting(conn: Conn, *, ids: list[int] | None = None, limit: int | None = None, offset: int = 0) -> list[Row]:
    return past_meeting_queries.meetings_to_publish(
        conn, before=city_today(conn), final_names=final_category_names(conn), heading=HEADING, ids=ids, limit=limit, offset=offset,
    )


@router.get("/past-meetings/waiting", response_model=list[PastMeetingWaitingOut])
def list_waiting_meetings(response: Response, _: dict = Depends(get_staff_user), limit: Limit = PAGE_SIZE, offset: Offset = 0):
    """Imported meetings that are not public yet, the oldest first."""
    with pool.connection() as conn:
        rows = cut_page(response, _waiting(conn, limit=limit + 1, offset=offset), limit, offset)
    return [{
        "id": m["id"], "title": m["title"], "body": m["body"], "meeting_date": m["meeting_date"].isoformat(),
        "packet": m["uploaded_packet_name"], "minutes": m["uploaded_minutes_name"], "attachments": len(m["attachments"]),
        "minutes_approved": m["minutes_status"] == "approved", "may_be_closed": _may_be_closed(m), "still_reading": m["still_reading"],
        "may_list_people": _may_list_people(m),
    } for m in rows]


def _named(meetings: list[Row]) -> str:
    """The first of them by name, and how many more."""
    names = [f"{m['body']}, {in_words(m['meeting_date'])}" for m in meetings[:10]]
    return "; ".join(names) + (f"; and {len(meetings) - 10} more" if len(meetings) > 10 else "")


def _ask(meetings: list[Row], approve_minutes: bool) -> None:
    closed, unread = [m for m in meetings if _may_be_closed(m)], [m for m in meetings if m["still_reading"]]
    people = [m for m in meetings if _may_list_people(m)]
    minutes = [m for m in meetings if m["uploaded_minutes_key"] and m["minutes_status"] != "approved"]
    ask_first(
        "publish", f"Publish {counted(len(meetings), 'past meeting')}?", button="Publish", danger=bool(closed or people), about=[m["id"] for m in meetings],
        because=[
            f"These look like closed meetings. Check that the public may see them: {_named(closed)}." if closed else "",
            f"These have many phone numbers, so they may list residents: {_named(people)}." if people else "",
            f"The scans of {counted(len(unread), 'meeting')} are still being read, so a closed meeting among them may not be noticed." if unread else "",
            "Anyone can then read them on the city's website. Nobody is emailed.",
            f"The minutes of {counted(len(minutes), 'meeting')} are approved too. After that only an administrator can change them."
            if approve_minutes and minutes else "",
            f"The minutes of {counted(len(minutes), 'meeting')} stay hidden until they are approved." if minutes and not approve_minutes else "",
        ],
    )


def _publish(meeting: Row, user: dict, *, approve_minutes: bool, reason: str) -> None:
    with pool.connection() as conn, conn.transaction():
        now = queries.lock_agenda(conn, meeting["id"])
        if not now or not finalize_agenda(conn, meeting["id"], user, quiet=True, reason=reason)[1]:
            raise Refusal("Somebody else has just published or deleted it.")
        if approve_minutes and now["uploaded_minutes_key"] and now["minutes_status"] != "approved":
            queries.update_agenda(conn, meeting["id"], {"minutes_status": "approved"})
            record_audit(
                user["username"], "agenda.minutes_approved", "agendas", meeting["id"], f"Approved minutes for '{now['title']}'", conn=conn,
            )


@router.post("/past-meetings/publish", response_model=PastMeetingsPublishedOut)
def publish_past_meetings(body: PublishPastMeetingsIn, user: dict = Depends(get_staff_user)):
    """Make these imported meetings public. Says for each that could not be published why."""
    require_not_demo_mode("Publishing imported meetings")
    with pool.connection() as conn:
        meetings = _waiting(conn, ids=body.agenda_ids)
    if not meetings:
        raise NotFound("None of these meetings is waiting to be published. Reload the page.")
    _ask(meetings, body.approve_minutes)
    refused = []
    for meeting in meetings:
        try:
            _publish(meeting, user, approve_minutes=body.approve_minutes, reason=body.reason)
        except Refusal as why:
            refused.append({"id": meeting["id"], "problem": error_text(why)})
    return {"published": len(meetings) - len(refused), "refused": refused}
