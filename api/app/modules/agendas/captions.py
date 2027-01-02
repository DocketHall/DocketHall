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

"""Captions for meeting recordings."""
import os
import re
from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import Response

from ...db.rows import Conn
from ...refusals import NotFound, Refusal
from ...saving.ask_first import ask_to_delete, ask_to_replace
from ...audit import record_audit
from ...auth.config import require_not_demo_mode
from ...db import pool
from ...registry import require_public_card_enabled
from . import caption_queries
from .finality import is_council_finalized
from .helpers import load_agenda
from ...storage import CAPTIONS, read_upload
from .own_boards import get_agenda_manager
from .staff_answers import AgendaDetailOut

router = APIRouter()




def _captions_name(conn: Conn, agenda_id: int) -> str:
    """The caption file the recording has now, or ""."""
    row = caption_queries.lock_captions_name(conn, agenda_id)
    return row["media_captions_name"] if row else ""


def ask_to_drop_captions(name: str) -> None:
    """Asks nothing when the recording has no caption file."""
    if name:
        ask_to_delete(f"the caption file {name}", because=["Its times fit only the recording it was made for."])


@router.post("/{agenda_id}/captions", response_model=AgendaDetailOut, response_model_exclude_unset=True)
def upload_media_captions(agenda_id: int, file: UploadFile = File(...), user: dict = Depends(get_agenda_manager)):
    """Attach a WebVTT caption file to the meeting recording."""
    require_not_demo_mode("Uploading caption files")
    raw = read_upload(file, CAPTIONS)
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise Refusal("Caption files must be UTF-8 text") from None
    if not re.match(r"WEBVTT(\s|$)", text) or "-->" not in text or "\x00" in text:
        raise Refusal("Upload a WebVTT (.vtt) caption file with timed captions")
    name = os.path.basename(file.filename or "captions.vtt")[:200]
    with pool.connection() as conn, conn.transaction():
        ask_to_replace(_captions_name(conn, agenda_id), name)
        if not caption_queries.save_captions(conn, agenda_id, text, name):
            raise Refusal("Save the meeting media URL before uploading captions")
        loaded = load_agenda(conn, agenda_id)
        record_audit(user["username"], "agenda.captions_uploaded", "agendas", str(agenda_id), f"Uploaded captions {name}", conn=conn)
    return loaded


@router.delete("/{agenda_id}/captions", response_model=AgendaDetailOut, response_model_exclude_unset=True)
def delete_media_captions(agenda_id: int, user: dict = Depends(get_agenda_manager)):
    require_not_demo_mode("Removing caption files")
    with pool.connection() as conn, conn.transaction():
        ask_to_drop_captions(_captions_name(conn, agenda_id))
        if not caption_queries.remove_captions(conn, agenda_id):
            raise NotFound("Agenda not found")
        loaded = load_agenda(conn, agenda_id)
        record_audit(user["username"], "agenda.captions_removed", "agendas", str(agenda_id), "Removed caption file", conn=conn)
    return loaded


@router.get("/public/{agenda_id}/captions.vtt", dependencies=[Depends(require_public_card_enabled("agendas"))], response_class=Response)
def get_public_media_captions(agenda_id: int):
    with pool.connection() as conn:
        row = None
        if is_council_finalized(conn, agenda_id):
            row = caption_queries.confirmed_captions(conn, agenda_id)
    if not row or not row["media_captions_vtt"]:
        raise NotFound("Captions not found")
    return Response(content=row["media_captions_vtt"], media_type="text/vtt; charset=utf-8", headers={"Cache-Control": "public, max-age=60"})
