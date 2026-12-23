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

from . import queries
from .publishing import named_finalized
from ..rows import Conn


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
    is_finalized = agenda["finalized_at"] is not None or named_finalized(agenda["status"])
    if (is_finalized or agenda["minutes_status"] == "approved") and user.get("role") != "admin":
        raise HTTPException(
            status_code=403,
            detail="Only an administrator can delete a finalized agenda or approved minutes",
        )
    kept: list[int] = []
    duplicates: list[int] = []
    for item in queries.agenda_items(conn, agenda_id):
        (duplicates if queries.item_is_elsewhere(conn, agenda_id, item) else kept).append(item["id"])

    keys = queries.document_object_keys(conn, duplicates)
    keys += [key for key in (agenda["uploaded_packet_key"], agenda["uploaded_minutes_key"]) if key]
    folder = ""
    if kept:
        date = agenda["meeting_date"]
        folder = f"From: {agenda['title']}" + (f" ({date.isoformat()})" if date else "")
        _move_to_backlog(conn, kept, folder, agenda["body"])
    queries.delete_agenda(conn, agenda_id)
    return DeletedAgenda(agenda["title"], len(kept), folder, keys)
