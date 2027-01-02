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

"""What staff do to calendar events. Each change is recorded in the same transaction."""
from __future__ import annotations


from ...auth.config import require_not_demo_mode
from ...refusals import NotFound, Refusal
from ...saving.ask_first import ask_to_delete
from ...audit import record_audit
from ...text.words import counted
from ...values.civic_time import parse_clock
from ...values.dates import in_words, parse_date, parse_optional_date
from ...db import pool
from ...values.field_errors import field_error
from ...registry.offers import FacilityRentals
from ...registry import find_offer
from ...db.rows import Conn, Row
from . import queries
from .models import CalendarEventIn, CalendarEventPatch
from .repeating import days_until

EVENT_CATEGORIES = ("Community Event", "Holiday / Closure", "Public Works", "Public Hearing", "Other")
_TEXTS = {"title", "start_time", "end_time", "location", "category", "description"}
_BAD_DATE = "Event date must be YYYY-MM-DD"


def _event_dict(r: Row) -> dict:
    return {
        "id": r["id"],
        "title": r["title"],
        "event_date": r["event_date"].isoformat() if r["event_date"] else None,
        "start_time": r["start_time"],
        "end_time": r["end_time"],
        "location": r["location"],
        "category": r["category"],
        "description": r["description"],
        "is_public": bool(r["is_public"]),
        "in_series": r["series_id"] is not None,
        "created_by": r["created_by"],
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
    }


def _known_category(typed: str) -> str:
    return typed if typed in EVENT_CATEGORIES else "Community Event"


def _check_times(start: str, end: str) -> None:
    """Refuse an end without a start, and one before it, except for an evening that runs past midnight."""
    first, last = parse_clock(start), parse_clock(end)
    if end and not start:
        raise field_error("Enter when the event starts, or leave out when it ends.", "start_time")
    if first and last and last < first and not (first >= (18, 0) and last <= (6, 0)):
        raise field_error("The event ends before it starts.", "end_time")


def list_events(limit: int, offset: int) -> list[dict]:
    with pool.connection() as conn:
        return [_event_dict(r) for r in queries.all_events(conn, limit, offset)]


def rental_warning(conn: Conn, r: Row) -> str:
    """What to tell staff when the event takes a place that is rented then. "" when nothing is."""
    rentals = find_offer(FacilityRentals)
    found = rentals.overlapping(conn, r["location"], r["event_date"], r["start_time"], r["end_time"]) if rentals else []
    return "; ".join(found)


def create_event(body: CalendarEventIn, username: str) -> dict:
    require_not_demo_mode("Creating calendar events")
    values = {name: text.strip() for name, text in body.model_dump(include=_TEXTS).items()}
    _check_times(values["start_time"], values["end_time"])
    days = days_until(parse_date(body.event_date, _BAD_DATE), body.repeats, parse_optional_date(body.repeats_until, field="repeats_until"))
    values |= {
        "category": _known_category(values["category"]),
        "is_public": body.is_public,
        "created_by": username,
    }
    with pool.connection() as conn:
        row = queries.insert_event(conn, {**values, "event_date": days[0]})
        if body.repeats:
            row = queries.start_series(conn, row["id"])
        later = [queries.insert_event(conn, {**values, "event_date": day, "series_id": row["id"]}) for day in days[1:]]
        said = f"Created event '{row['title']}'" + (f", {len(days)} times until {in_words(days[-1])}" if later else "")
        record_audit(username, "calendar.event_created", "calendar_events", row["id"], said, conn=conn)
        warning = rental_warning(conn, row) if not later else "; ".join(
            f"on {in_words(event['event_date'])} {found}" for event in (row, *later) if (found := rental_warning(conn, event))
        )
    return {**_event_dict(row), "rental_warning": warning, **({"how_many_added": len(days)} if later else {})}


def _read_changes(body: CalendarEventPatch) -> dict:
    changes: dict = {name: text.strip() for name, text in body.model_dump(include=_TEXTS, exclude_none=True).items()}
    if body.event_date is not None:
        changes["event_date"] = parse_date(body.event_date, _BAD_DATE)
    if "category" in changes:
        changes["category"] = _known_category(changes["category"])
    if body.is_public is not None:
        changes["is_public"] = body.is_public
    if not changes:
        raise Refusal("No fields to update")
    return changes


def update_event(event_id: int, body: CalendarEventPatch, username: str) -> dict:
    require_not_demo_mode("Updating calendar events")
    changes = _read_changes(body)
    with pool.connection() as conn:
        row = queries.update_event(conn, event_id, changes)
        if not row:
            raise NotFound("Event not found")
        if {"start_time", "end_time"} & changes.keys():
            _check_times(row["start_time"], row["end_time"])  # raising rolls the change back
        record_audit(username, "calendar.event_updated", "calendar_events", event_id, f"Updated event '{row['title']}'", conn=conn)
        warning = rental_warning(conn, row)
    return {**_event_dict(row), "rental_warning": warning}


def delete_event(conn: Conn, event_id: int, username: str, *, and_later: bool = False) -> str:
    """Returns the title of the event that is gone. With ``and_later``, those that repeat it after that day go too."""
    require_not_demo_mode("Deleting calendar events")
    title = queries.lock_event(conn, event_id)
    if title is None:
        raise NotFound("Event not found")
    gone = queries.this_and_later(conn, event_id) if and_later else [event_id]
    ask_to_delete(
        f"“{title}” from the calendar",
        because=[f"It and {counted(len(gone) - 1, 'later event')} are deleted, also those that were changed since."] if len(gone) > 1 else (),
    )
    queries.delete_events(conn, gone)
    said = f"Deleted event '{title}'" + (f" and {counted(len(gone) - 1, 'later event')}" if len(gone) > 1 else "")
    record_audit(username, "calendar.event_deleted", "calendar_events", event_id, said, conn=conn)
    return title
