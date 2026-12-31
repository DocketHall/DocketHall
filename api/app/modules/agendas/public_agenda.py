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

"""One agenda as residents see it."""
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response

from ...values.civic_time import city_today
from ...db import pool
from ...people.public_names import public_author_name
from ...registry import require_public_card_enabled
from .finality import is_council_finalized
from .helpers import load_agenda, load_preferences
from .answers import PublicAgendaOut
from .member_names import with_public_names
from .participation import comments_open, meeting_of, speakers_open

router = APIRouter()


@router.get(
    "/public/{agenda_id}", dependencies=[Depends(require_public_card_enabled("agendas"))],
    response_model=PublicAgendaOut,
    response_model_exclude_unset=True,
)
def get_public_agenda_detail(agenda_id: int, response: Response):
    with pool.connection() as conn:
        if not is_council_finalized(conn, agenda_id):
            raise HTTPException(status_code=404, detail="Published agenda not found")
        agenda = load_agenda(conn, agenda_id)
        if not agenda:
            raise HTTPException(status_code=404, detail="Agenda not found")
        items = with_public_names(conn, agenda["items"])
        held_on, held_at, cancelled = meeting_of(conn, agenda_id)
        takes_comments, takes_speakers = comments_open(conn, held_on, held_at, cancelled), speakers_open(conn, held_on, cancelled)
        location = load_preferences(conn)["meeting_location"]
        # The board has nothing to show until the clerk starts it, or the meeting day comes.
        board_open = not cancelled and (bool(agenda["live_board_active"]) or held_on == city_today(conn))
        c_rows = conn.execute(
            "SELECT c.id, c.agenda_item_id, i.position, i.title, c.author_name, c.body, c.created_at "
            "FROM agenda_public_comments c "
            "LEFT JOIN agenda_items i ON i.id = c.agenda_item_id AND i.agenda_id = c.agenda_id "
            "WHERE c.agenda_id = %s AND c.status = 'approved' "
            "ORDER BY c.id DESC LIMIT 200",
            (agenda_id,),
        ).fetchall()
    # Asked for again each time: an older copy would lack the comment its author just posted.
    response.headers["Cache-Control"] = "no-cache"
    response.headers["Vary"] = "Host"
    return {
        "id": agenda["id"],
        "title": agenda["title"],
        "body": agenda["body"],
        "meeting_date": agenda["meeting_date"],
        "meeting_time": agenda["meeting_time"],
        "media_url": agenda["media_url"],
        "media_type": agenda["media_type"],
        # Unreviewed text is not shown to residents.
        "media_transcript": agenda["media_transcript"] if agenda["media_captions_confirmed"] else "",
        "has_transcript": agenda["has_transcript"],
        "has_captions": agenda["has_captions"],
        "minutes_status": agenda["minutes_status"],
        "comments_open": takes_comments,
        "speakers_open": takes_speakers,
        "cancelled": cancelled,
        "meeting_location": location,
        "live_board_open": board_open,
        "items": [
            {
                "id": it["id"],
                "position": it["position"],
                "title": it["title"],
                "description": it["description"],
                "section": it["section"],
                "presenter": it["presenter"],
                "recommended_motion": it["recommended_motion"],
                "video_timestamp": it.get("video_timestamp", ""),
            }
            for it in items
        ],
        "public_comments": [
            {
                "id": r["id"],
                "agenda_item_id": r["agenda_item_id"],
                "item_position": r["position"],
                "item_title": r["title"] or "",
                "author_name": public_author_name(r["author_name"]),
                "body": r["body"],
                "created_at": r["created_at"].isoformat() if r["created_at"] else None,
            }
            for r in c_rows
        ],
    }
