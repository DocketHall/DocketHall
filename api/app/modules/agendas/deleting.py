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

"""Deleting an agenda. Items that are nowhere else go to the backlog, in a folder named for the meeting."""
from __future__ import annotations

from dataclasses import dataclass

from fastapi import HTTPException

from ...auth.sessions import is_full_admin
from ...pdf_accessibility import companions as pdf_companions
from ...db.rows import Conn
from . import queries
from .finality import is_final, minutes_locked
from .publishing import withdraw_agenda
from ...values.dates import long_date
from ...text.words import counted


@dataclass(frozen=True)
class DeletedAgenda:
    title: str
    moved_to_backlog: int
    folder: str
    object_keys: list[str]


def _move_to_backlog(conn: Conn, item_ids: list[int], folder: str, governing_body: str) -> None:
    for position, item_id in enumerate(item_ids, start=queries.next_backlog_position(conn)):
        queries.move_item_to_folder(conn, item_id, position=position, folder=folder, target_body=governing_body)


def delete_agenda(conn: Conn, agenda_id: int, user: dict) -> DeletedAgenda:
    """Delete an agenda in the caller's transaction. Remove the stored files after it commits."""
    agenda = queries.lock_agenda(conn, agenda_id)
    if not agenda:
        raise HTTPException(status_code=404, detail="Agenda not found")
    if minutes_locked(agenda, user) or (is_final(conn, agenda) and not is_full_admin(user)):
        raise HTTPException(
            status_code=403,
            detail="Only an administrator can delete a published agenda or approved minutes",
        )
    items = queries.agenda_items(conn, agenda_id)
    kept = [item["id"] for item in items if not queries.item_is_elsewhere(conn, agenda_id, item)]
    lost = len(items) - len(kept)
    withdraw_agenda(
        conn, agenda, title=f'Delete the agenda "{agenda["title"]}"?', button="Delete",
        because=[
            f"{counted(len(kept), 'item that is', 'items that are')} on no other agenda will move to Todos & Backlog." if kept else "",
            f"{counted(lost, 'item that is', 'items that are')} also elsewhere will be deleted with it." if lost else "",
            "This cannot be undone.",
        ],
    )
    keys = [key for key in (agenda["uploaded_packet_key"], agenda["uploaded_minutes_key"]) if key]
    for kind in ("agenda_packet", "agenda_minutes"):
        keys += pdf_companions.forget_originals(conn, kind, [agenda_id])
    folder = ""
    if kept:
        date = agenda["meeting_date"]
        folder = f"From: {agenda['title']}" + (f" ({long_date(date)})" if date else "")
        _move_to_backlog(conn, kept, folder, agenda["body"])
    queries.delete_agenda(conn, agenda_id)
    return DeletedAgenda(agenda["title"], len(kept), folder, keys)
