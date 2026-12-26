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

from ...offers import FacilityRentals
from ...pdf_accessibility import companions as pdf_companions
from ...registry import find_offer
from ...rows import Conn, Row
from . import helpers, queries


def require_configured_body(prefs: dict, body: str) -> None:
    if body not in prefs["bodies"]:
        raise HTTPException(status_code=400, detail="Body must be one of the configured agenda bodies")


def add_backlog_item(conn: Conn, values: dict) -> int:
    """Put a new item at the end of the backlog."""
    return queries.insert_item(conn, {"agenda_id": None, "position": queries.next_backlog_position(conn), **values})


def remove_item(conn: Conn, agenda_id: int, item_id: int) -> tuple[str, list[str]] | None:
    """Delete an item. Return its title and the stored files to remove after commit, or None."""
    documents = queries.lock_item_documents(conn, item_id)
    row = queries.delete_item(conn, item_id, agenda_id)
    if not row:
        return None
    helpers.renumber_items(conn, agenda_id)
    helpers.touch_agenda(conn, agenda_id)
    return row["title"], unused_files(conn, documents)


def unused_files(conn: Conn, documents: list[Row]) -> list[str]:
    """The stored files of deleted documents, and the originals kept for them, that nothing else uses.

    Call it after the rows are deleted, and remove the files after commit.
    """
    keys = [d["object_key"] for d in documents if d["object_key"]]
    keys += pdf_companions.forget_originals(conn, "agenda_document", [d["id"] for d in documents])
    in_use = queries.object_keys_in_use(conn, keys) | pdf_companions.kept_as_originals(conn, keys)
    return [key for key in dict.fromkeys(keys) if key not in in_use]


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
