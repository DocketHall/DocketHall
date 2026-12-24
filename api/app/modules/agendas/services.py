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

from fastapi import HTTPException

from ...rows import Conn
from . import helpers, queries


def require_configured_body(prefs: dict, body: str) -> None:
    if body not in prefs["bodies"]:
        raise HTTPException(status_code=400, detail="Body must be one of the configured agenda bodies")


def add_backlog_item(conn: Conn, values: dict) -> int:
    """Put a new item at the end of the backlog."""
    return queries.insert_item(conn, {"agenda_id": None, "position": queries.next_backlog_position(conn), **values})


def remove_item(conn: Conn, agenda_id: int, item_id: int) -> tuple[str, list[str]] | None:
    """Delete an item. Return its title and the stored files to remove after commit, or None."""
    keys = queries.lock_item_object_keys(conn, item_id)
    row = queries.delete_item(conn, item_id, agenda_id)
    if not row:
        return None
    helpers.renumber_items(conn, agenda_id)
    helpers.touch_agenda(conn, agenda_id)
    return row["title"], keys


def loaded_agenda(conn: Conn, agenda_id: int) -> dict:
    """An agenda with its items, documents and log, or a 404 answer."""
    agenda = helpers.load_agenda(conn, agenda_id)
    if agenda is None:
        raise HTTPException(status_code=404, detail="Agenda not found")
    return agenda
