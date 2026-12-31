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

"""Cancelling a meeting whose agenda is published, and taking that back.

The agenda stays on the website, marked as cancelled, because people look for it there. Comments and speaker sign-up
close, and subscribers are told both times.
"""
from fastapi import APIRouter, Depends, HTTPException

from ...subscriptions.announcements import who_is_emailed
from ...saving.ask_first import ask_first
from ...audit import record_audit
from ...values.civic_time import city_today
from ...db import pool
from ...db.rows import Conn, Row
from ...saving.writes import NOW
from . import queries
from .finality import is_council_finalized
from .helpers import get_staff_user, log_agenda_event
from .publishing import TOPIC, tell_of_change
from .services import loaded_agenda
from .staff_answers import AgendaDetailOut

router = APIRouter()


def _lock_coming_meeting(conn: Conn, agenda_id: int) -> Row:
    agenda = queries.lock_agenda(conn, agenda_id)
    if not agenda:
        raise HTTPException(status_code=404, detail="Agenda not found")
    if not is_council_finalized(conn, agenda_id):
        raise HTTPException(status_code=409, detail="Residents have not been told of this meeting, because its agenda is not published. Delete the agenda instead.")
    if agenda["meeting_date"] and agenda["meeting_date"] < city_today(conn):
        raise HTTPException(status_code=409, detail="The day of this meeting has passed.")
    return agenda


@router.post("/{agenda_id}/cancel", response_model=AgendaDetailOut, response_model_exclude_unset=True)
def cancel_meeting(agenda_id: int, user: dict = Depends(get_staff_user)):
    with pool.connection() as conn, conn.transaction():
        agenda = _lock_coming_meeting(conn, agenda_id)
        if agenda["cancelled_at"] is not None:
            raise HTTPException(status_code=409, detail="This meeting is already cancelled.")
        reason = ask_first(
            "cancel-meeting", f'Cancel the meeting "{agenda["title"]}"?', button="Cancel Meeting", danger=True,
            because=[
                "Its agenda stays on the city's website, marked as cancelled. Comments and speaker sign-up close.",
                "The reason is kept in the log for staff. Residents do not see it.",
                who_is_emailed(conn, TOPIC),
            ],
            reason="Why the meeting is cancelled",
        )
        queries.update_agenda(conn, agenda_id, {"cancelled_at": NOW})
        log_agenda_event(conn, agenda_id, "meeting_cancelled", user["username"], reason)
        record_audit(user["username"], "agenda.meeting_cancelled", "agendas", agenda_id, f"Cancelled the meeting '{agenda['title']}'. Reason: {reason}", conn=conn)
        tell_of_change(conn, agenda, "Meeting Cancelled", f"The meeting of {agenda['body']} ({agenda['title']}) is cancelled.")
        return loaded_agenda(conn, agenda_id)


@router.post("/{agenda_id}/uncancel", response_model=AgendaDetailOut, response_model_exclude_unset=True)
def uncancel_meeting(agenda_id: int, user: dict = Depends(get_staff_user)):
    with pool.connection() as conn, conn.transaction():
        agenda = _lock_coming_meeting(conn, agenda_id)
        if agenda["cancelled_at"] is None:
            raise HTTPException(status_code=409, detail="This meeting is not cancelled.")
        ask_first(
            "uncancel-meeting", f'Hold the meeting "{agenda["title"]}" after all?', button="Hold the Meeting",
            because=["The city's website no longer says that it is cancelled.", who_is_emailed(conn, TOPIC)],
        )
        queries.update_agenda(conn, agenda_id, {"cancelled_at": None})
        log_agenda_event(conn, agenda_id, "meeting_uncancelled", user["username"])
        record_audit(user["username"], "agenda.meeting_uncancelled", "agendas", agenda_id, f"Took back the cancellation of '{agenda['title']}'", conn=conn)
        tell_of_change(conn, agenda, "Meeting Will Be Held", f"The meeting of {agenda['body']} ({agenda['title']}) will be held after all.")
        return loaded_agenda(conn, agenda_id)
