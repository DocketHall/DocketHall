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
"""Notes that a council member writes for themselves while reading a packet.

No screen shows them to anybody else, and neither the search nor the assistant reads them. They are in the backups of the
city, and the guide says so.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from ...auth.config import require_not_demo_mode
from ...auth.roles import has_permission
from ...auth.sessions import require_session_authenticated
from ...db import pool
from ...db.rows import Conn, Row
from ...refusals import NotFound
from ...values.dates import day_text
from . import member_names, member_note_queries, queries
from .helpers import get_agenda_viewer_user
from .staff_answers import NoteSavedOut, PacketNotesOut

router = APIRouter()


class NoteIn(BaseModel):
    note: str = Field(..., max_length=20_000)


def get_note_writer(request: Request) -> dict:
    """Somebody who may read packets, signed in themselves: a token never gets at private notes."""
    require_session_authenticated(request)
    return get_agenda_viewer_user(request)


def _agenda(conn: Conn, agenda_id: int, user: dict) -> Row:
    agenda = queries.agenda_details(conn, agenda_id, published_only=not has_permission(user, "agendas.manage"))
    if not agenda:
        raise NotFound("Agenda not found")
    return agenda


@router.get("/{agenda_id}/my-notes", response_model=PacketNotesOut)
def read_my_notes(agenda_id: int, user: dict = Depends(get_note_writer)):
    with pool.connection() as conn:
        agenda = _agenda(conn, agenda_id, user)
        notes = member_note_queries.notes_of(conn, user["id"], agenda_id)
        rows = [dict(zip(row.keys(), row, strict=True)) for row in queries.agenda_items(conn, agenda_id)]
        items = member_names.with_public_names(conn, rows)
    return {
        "agenda_id": agenda["id"], "title": agenda["title"], "body": agenda["body"], "meeting_date": day_text(agenda["meeting_date"]),
        "note": notes.get(None, ""),
        "items": [
            {"agenda_item_id": i["id"], "section": i["section"], "title": i["title"], "recommended_motion": i["recommended_motion"], "note": notes.get(i["id"], "")}
            for i in items
        ],
    }


@router.put("/{agenda_id}/my-note", response_model=NoteSavedOut)
def save_my_note(agenda_id: int, body: NoteIn, user: dict = Depends(get_note_writer)):
    # audit-exempt: the note is private, and so is that it was written
    require_not_demo_mode("Saving private notes")
    note = body.note.strip()
    with pool.connection() as conn:
        _agenda(conn, agenda_id, user)
        member_note_queries.save_note(conn, user["id"], note, agenda_id=agenda_id)
    return {"note": note}


@router.put("/{agenda_id}/items/{item_id}/my-note", response_model=NoteSavedOut)
def save_my_item_note(agenda_id: int, item_id: int, body: NoteIn, user: dict = Depends(get_note_writer)):
    # audit-exempt: the note is private, and so is that it was written
    require_not_demo_mode("Saving private notes")
    note = body.note.strip()
    with pool.connection() as conn:
        _agenda(conn, agenda_id, user)
        if not queries.agenda_item(conn, agenda_id, item_id):
            raise NotFound("Agenda item not found")
        member_note_queries.save_note(conn, user["id"], note, item_id=item_id)
    return {"note": note}
