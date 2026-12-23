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

Each checks the request and the permission. The rules are in ``public_month``, ``event_files`` and
``event_editing``, and the SQL in ``events`` and ``meetings``.
"""
from fastapi import APIRouter, Depends, Query, Response

from ..auth.config import require_not_demo_mode
from ..auth.sessions import require_permission
from ..paging import cut_page
from ..registry import require_public_card_enabled
from . import event_editing
from .event_answers import PublicCalendarOut
from .event_files import EventKind, event_file
from .event_models import CalendarEventIn, CalendarEventPatch
from .public_month import public_month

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


@router.get("/public/ics", dependencies=[Depends(require_public_card_enabled("calendar"))])
def download_event_ics(kind: EventKind, item_id: int):
    return Response(
        content=event_file(kind, item_id).encode("utf-8"),
        media_type="text/calendar",
        headers={
            "Content-Disposition": f'attachment; filename="{kind}-{item_id}.ics"',
            "X-Content-Type-Options": "nosniff",
        },
    )


# ------------------------------------------------------------------ staff


@router.get("/events")
def list_calendar_events(
    response: Response,
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _: dict = Depends(require_permission("calendar.manage")),
):
    return cut_page(response, event_editing.list_events(limit + 1, offset), limit, offset)


@router.post("/events", status_code=201)
def create_calendar_event(body: CalendarEventIn, user: dict = Depends(require_permission("calendar.manage"))):
    require_not_demo_mode("Creating calendar events")
    # audit-exempt: event_editing.create_event calls record_audit()
    return event_editing.create_event(body, user["username"])


@router.patch("/events/{ev_id}")
def update_calendar_event(ev_id: int, body: CalendarEventPatch, user: dict = Depends(require_permission("calendar.manage"))):
    require_not_demo_mode("Updating calendar events")
    # audit-exempt: event_editing.update_event calls record_audit()
    return event_editing.update_event(ev_id, body, user["username"])


@router.delete("/events/{ev_id}")
def delete_calendar_event(ev_id: int, user: dict = Depends(require_permission("calendar.manage"))):
    require_not_demo_mode("Deleting calendar events")
    # audit-exempt: event_editing.delete_event calls record_audit()
    event_editing.delete_event(ev_id, user["username"])
    return {"deleted": True, "id": ev_id}
