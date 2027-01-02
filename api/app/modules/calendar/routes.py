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

"""City calendar endpoints: the public month, files for a resident's own calendar, and events staff keep.

Each checks the request and the permission. The rules are in ``public_month``, ``files`` and
``editing``, and the SQL in ``queries`` and ``meetings``.
"""
from fastapi import APIRouter, Depends, Query, Response

from ...auth.sessions import require_permission
from ...db import pool
from ...answers.paging import cut_page
from ...registry import require_public_card_enabled
from . import editing
from .answers import PublicCalendarOut
from .files import EventKind, calendar_to_follow, event_file
from .models import CalendarEventIn, CalendarEventPatch
from .public_month import public_month
from ...answers import DeletedOut
from .staff_answers import CalendarEventOut

router = APIRouter(prefix="/api/calendar", tags=["calendar"])


# ------------------------------------------------------------------ public


@router.get(
    "/public", dependencies=[Depends(require_public_card_enabled("calendar"))],
    response_model=PublicCalendarOut,
    response_model_exclude_unset=True,
)
def get_public_calendar(month: str = Query("", max_length=16)):
    """Return public meetings, city events, approved facility bookings, and reservable facilities."""
    return public_month(month)


@router.get("/public/ics", dependencies=[Depends(require_public_card_enabled("calendar"))], response_class=Response)
def download_event_ics(kind: EventKind, item_id: int):
    return Response(
        content=event_file(kind, item_id).encode("utf-8"),
        media_type="text/calendar",
        headers={
            "Content-Disposition": f'attachment; filename="{kind}-{item_id}.ics"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/public/feed.ics", dependencies=[Depends(require_public_card_enabled("calendar"))], response_class=Response)
def follow_calendar(board: str = Query("", max_length=500)):
    """The address that a calendar app subscribes to."""
    return Response(
        content=calendar_to_follow(board).encode("utf-8"), media_type="text/calendar", headers={"X-Content-Type-Options": "nosniff"},
    )


# ------------------------------------------------------------------ staff


@router.get("/events", response_model=list[CalendarEventOut], response_model_exclude_unset=True)
def list_calendar_events(
    response: Response,
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _: dict = Depends(require_permission("calendar.manage")),
):
    return cut_page(response, editing.list_events(limit + 1, offset), limit, offset)


@router.post("/events", status_code=201, response_model=CalendarEventOut, response_model_exclude_unset=True)
def create_calendar_event(body: CalendarEventIn, user: dict = Depends(require_permission("calendar.manage"))):
    # audit-exempt: editing.create_event calls record_audit()
    return editing.create_event(body, user["username"])


@router.patch("/events/{ev_id}", response_model=CalendarEventOut, response_model_exclude_unset=True)
def update_calendar_event(ev_id: int, body: CalendarEventPatch, user: dict = Depends(require_permission("calendar.manage"))):
    # audit-exempt: editing.update_event calls record_audit()
    return editing.update_event(ev_id, body, user["username"])


@router.delete("/events/{ev_id}", response_model=DeletedOut, response_model_exclude_unset=True)
def delete_calendar_event(ev_id: int, and_later: bool = False, user: dict = Depends(require_permission("calendar.manage"))):
    # audit-exempt: editing.delete_event calls record_audit()
    with pool.connection() as conn:
        editing.delete_event(conn, ev_id, user["username"], and_later=and_later)
    return {"deleted": True, "id": ev_id}
