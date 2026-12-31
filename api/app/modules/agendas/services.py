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

"""Agenda rules shared by the staff screens and the assistant.

Callers check permission and that the agenda may be changed, and own the transaction.
"""
from __future__ import annotations

from datetime import date

from fastapi import HTTPException

from ...auth.config import require_not_demo_mode
from ...saving.ask_first import ask_first
from ...values.civic_time import city_today, parse_clock
from ...values.dates import add_months, in_words
from ...values.field_errors import field_error
from ...registry.offers import AgendaBacklog, FacilityRentals, MeetingItem, MeetingItems
from ...pdf_accessibility import companions as pdf_companions
from ...registry import find_offer
from ...db.rows import Conn, Row
from . import helpers, queries
from .finality import require_agenda_not_finalized, require_minutes_editable
from .models import ItemIn, ItemPatch


def require_configured_body(prefs: dict, body: str) -> None:
    if body not in prefs["bodies"]:
        raise HTTPException(status_code=400, detail="Body must be one of the configured agenda bodies")


def ask_about_meeting_day(conn: Conn, day: date) -> None:
    """Ask about a day that is more likely a slip than meant. Meetings of long ago are added to the records on purpose."""
    today = city_today(conn)
    if day < today:
        why = "That day has passed. Go on only to add an earlier meeting to the city's records."
    elif day > add_months(today, 24):
        why = "That is more than two years from now."
    else:
        return
    ask_first("meeting-day", f"Is {in_words(day)} the right day for this meeting?", because=why, button="Use This Date")


def require_clock_time(text: str) -> None:
    """The posting deadline and the end of speaker sign-up are counted from it. A meeting may have no time yet."""
    if text and not parse_clock(text):
        raise field_error("Enter a time such as 6:30 PM", "meeting_time")


def add_backlog_item(conn: Conn, values: dict) -> int:
    """Put a new item at the end of the backlog."""
    return queries.insert_item(conn, {"agenda_id": None, "position": queries.next_backlog_position(conn), **values})


AGENDA_BACKLOG = AgendaBacklog(add=lambda conn, item: add_backlog_item(conn, item._asdict()))


def add_item_to_agenda(conn: Conn, agenda_id: int, body: ItemIn, user: dict) -> int:
    """Put a new item at the end of its section. Returns its ID."""
    require_agenda_not_finalized(conn, agenda_id)
    require_minutes_editable(conn, agenda_id, user)
    return insert_new_item(conn, agenda_id, body)


def insert_new_item(conn: Conn, agenda_id: int, body: ItemIn, **columns) -> int:
    """The same, for a caller that has checked that the agenda may be changed."""
    texts = {name: value.strip() for name, value in body.model_dump().items()}
    position = helpers.next_item_position(conn, agenda_id, texts["section"], texts["title"])
    item_id = queries.insert_item(conn, {"agenda_id": agenda_id, "position": position, **texts, **columns})
    helpers.touch_agenda(conn, agenda_id)
    return item_id


def _add_offered_item(conn: Conn, agenda_id: int, item: MeetingItem, user: dict) -> int:
    return add_item_to_agenda(conn, agenda_id, ItemIn(**item._asdict()), user)


MEETING_ITEMS = MeetingItems(add=_add_offered_item)


def merge_items(conn: Conn, agenda_id: int, keep_id: int, remove_id: int, changes: ItemPatch, user: dict) -> str:
    """Fold one item into another, with the documents of both. Returns the title of the one that is gone."""
    require_not_demo_mode("Merging agenda items")
    require_agenda_not_finalized(conn, agenda_id)
    require_minutes_editable(conn, agenda_id, user)
    if keep_id == remove_id:
        raise HTTPException(status_code=400, detail="keep_item_id and remove_item_id must be different")
    kept, gone = queries.agenda_item(conn, agenda_id, keep_id), queries.agenda_item(conn, agenda_id, remove_id)
    if not kept or not gone:
        raise HTTPException(status_code=404, detail=f"Both items (#{keep_id}, #{remove_id}) must exist on agenda #{agenda_id}")
    ask_first(
        "merge", f"Merge “{gone['title']}” into “{kept['title']}”?", button="Merge", danger=True,
        because=["The documents of both are kept. The text of the item that is merged away is not. This cannot be undone."],
    )
    queries.update_item(conn, keep_id, changes.model_dump(exclude_none=True), agenda_id=agenda_id)
    queries.move_item_documents(conn, remove_id, keep_id)
    queries.delete_item(conn, remove_id, agenda_id)
    helpers.renumber_items(conn, agenda_id)
    helpers.touch_agenda(conn, agenda_id)
    return gone["title"]


def remove_item(conn: Conn, agenda_id: int, item_id: int) -> tuple[str, list[str]] | None:
    """Delete an item. Return its title and its stored files, for ``remove_unused_files`` after commit, or None."""
    documents = queries.lock_item_documents(conn, item_id)
    row = queries.delete_item(conn, item_id, agenda_id)
    if not row:
        return None
    helpers.renumber_items(conn, agenda_id)
    helpers.touch_agenda(conn, agenda_id)
    return row["title"], files_of(conn, documents)


def files_of(conn: Conn, documents: list[Row]) -> list[str]:
    """The stored files of deleted documents and the originals kept for them, for ``remove_unused_files`` after commit."""
    keys = [d["object_key"] for d in documents if d["object_key"]]
    sidecars = [f"{k}.source.json" for k in keys if k.lower().endswith(".pdf")]
    return keys + sidecars + pdf_companions.forget_originals(conn, "agenda_document", [d["id"] for d in documents])


def loaded_agenda(conn: Conn, agenda_id: int) -> dict:
    """An agenda with its items, documents and log, or a 404 answer."""
    agenda = helpers.load_agenda(conn, agenda_id)
    if agenda is None:
        raise HTTPException(status_code=404, detail="Agenda not found")
    return agenda


def rental_warning(conn: Conn, day: date | None, meeting_time: str) -> str:
    """What to tell staff when a meeting takes a place that is rented then. "" when nothing is.

    With no Meeting Location set the meeting could be anywhere, so every rental that day is named.
    """
    rentals = find_offer(FacilityRentals)
    if not rentals or not day:  # harmless: without reservations there is nothing to overlap, and no day matches none
        return ""
    where = helpers.load_preferences(conn)["meeting_location"]
    if where.strip():
        return "; ".join(rentals.overlapping(conn, where, day, meeting_time, ""))
    found = "; ".join(rentals.that_day(conn, day))
    return f"{found}, and no Meeting Location is set in the agenda preferences" if found else ""
