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
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response

from ...db.rows import Conn
from ...saving.ask_first import ask_to_delete, ask_to_replace
from ...audit import record_audit
from ...auth.config import require_not_demo_mode
from ...db import pool
from ...registry import require_public_card_enabled
from .finality import is_council_finalized
from .helpers import load_agenda, get_staff_user
from ...storage import CAPTIONS, read_upload_now
from .staff_answers import AgendaDetailOut

router = APIRouter()




def _captions_name(conn: Conn, agenda_id: int) -> str:
    """The caption file the recording has now, or ""."""
    row = conn.execute("SELECT media_captions_name FROM agendas WHERE id = %s FOR UPDATE", (agenda_id,)).fetchone()
    return row["media_captions_name"] if row else ""


def ask_to_drop_captions(name: str) -> None:
    """Asks nothing when the recording has no caption file."""
    if name:
        ask_to_delete(f"the caption file {name}", because=["Its times fit only the recording it was made for."])


@router.post("/{agenda_id}/captions", response_model=AgendaDetailOut, response_model_exclude_unset=True)
def upload_media_captions(agenda_id: int, file: UploadFile = File(...), user: dict = Depends(get_staff_user)):
    """Attach a WebVTT caption file to the meeting recording."""
    require_not_demo_mode("Uploading caption files")
    raw = read_upload_now(file, CAPTIONS)
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="Caption files must be UTF-8 text") from None
    if not re.match(r"WEBVTT(\s|$)", text) or "-->" not in text or "\x00" in text:
        raise HTTPException(status_code=400, detail="Upload a WebVTT (.vtt) caption file with timed captions")
    name = os.path.basename(file.filename or "captions.vtt")[:200]
    with pool.connection() as conn, conn.transaction():
        ask_to_replace(_captions_name(conn, agenda_id), name)
        # On an unpublished agenda the new file still has to be checked.
        row = conn.execute(
            "UPDATE agendas SET media_captions_vtt = %s, media_captions_name = %s, "
            "media_captions_confirmed = media_captions_confirmed AND finalized_at IS NOT NULL, updated_at = now() "
            "WHERE id = %s AND media_url <> '' RETURNING id",
            (text, name, agenda_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=400, detail="Save the meeting media URL before uploading captions")
        loaded = load_agenda(conn, agenda_id)
        record_audit(user["username"], "agenda.captions_uploaded", "agendas", str(agenda_id), f"Uploaded captions {name}", conn=conn)
    return loaded


@router.delete("/{agenda_id}/captions", response_model=AgendaDetailOut, response_model_exclude_unset=True)
def delete_media_captions(agenda_id: int, user: dict = Depends(get_staff_user)):
    require_not_demo_mode("Removing caption files")
    with pool.connection() as conn, conn.transaction():
        ask_to_drop_captions(_captions_name(conn, agenda_id))
        row = conn.execute(
            "UPDATE agendas SET media_captions_vtt = '', media_captions_name = '', "
            "media_captions_confirmed = media_captions_confirmed AND finalized_at IS NOT NULL, updated_at = now() "
            "WHERE id = %s RETURNING id",
            (agenda_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Agenda not found")
        loaded = load_agenda(conn, agenda_id)
        record_audit(user["username"], "agenda.captions_removed", "agendas", str(agenda_id), "Removed caption file", conn=conn)
    return loaded


@router.get("/public/{agenda_id}/captions.vtt", dependencies=[Depends(require_public_card_enabled("agendas"))], response_class=Response)
def get_public_media_captions(agenda_id: int):
    with pool.connection() as conn:
        row = None
        if is_council_finalized(conn, agenda_id):
            row = conn.execute(
                "SELECT media_captions_vtt FROM agendas WHERE id = %s AND media_captions_confirmed", (agenda_id,)
            ).fetchone()
    if not row or not row["media_captions_vtt"]:
        raise HTTPException(status_code=404, detail="Captions not found")
    return Response(content=row["media_captions_vtt"], media_type="text/vtt; charset=utf-8", headers={"Cache-Control": "public, max-age=60"})
