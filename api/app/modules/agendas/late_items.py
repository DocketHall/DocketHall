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

"""An item that is added after an agenda was published, without taking the agenda off the website.

It needs a reason, which the log keeps, and subscribers are told. Its own files can be added until the day of the
meeting is over. Everything else on a published agenda stays as ``finality`` says.
"""
from typing import NamedTuple

from fastapi import APIRouter, Depends, HTTPException

from ...subscriptions.announcements import who_is_emailed
from ...saving.ask_first import ask_first
from ...audit import record_audit
from ...values.civic_time import city_today
from ...db import pool
from ...db.rows import Conn, Row
from ...saving.writes import NOW
from . import packet_queue, queries
from .finality import is_council_finalized, is_final, require_minutes_unlocked
from .helpers import get_staff_user, log_agenda_event
from .models import ItemIn
from .publishing import TOPIC, tell_of_change
from .services import insert_new_item, loaded_agenda
from .staff_answers import AgendaDetailOut

router = APIRouter()


def _require_meeting_ahead(conn: Conn, agenda: Row) -> None:
    if agenda["cancelled_at"] is not None:
        raise HTTPException(status_code=409, detail="This meeting is cancelled, so nothing can be added to its agenda.")
    if agenda["meeting_date"] and agenda["meeting_date"] < city_today(conn):
        raise HTTPException(status_code=409, detail="This meeting is over, so nothing can be added to its agenda.")


class GoesOut(NamedTuple):
    """When residents can read a file that is added to an agenda now: at once, by itself later, or neither."""
    public: bool
    scheduled: bool


def require_item_takes_files(conn: Conn, agenda_id: int, item_id: int) -> GoesOut:
    """Refuse a change of files on a published agenda, unless their item was added late.

    Locks the agenda.
    """
    agenda = queries.lock_agenda(conn, agenda_id)
    if not agenda:
        raise HTTPException(status_code=404, detail="Agenda not found")
    if not is_final(conn, agenda):
        return GoesOut(public=False, scheduled=agenda["scheduled_publish_at"] is not None)
    if not queries.is_late_item(conn, agenda_id, item_id):
        raise HTTPException(status_code=400, detail="This agenda is published and cannot be changed. An administrator can reopen it.")
    _require_meeting_ahead(conn, agenda)
    return GoesOut(public=True, scheduled=False)


def note_late_file(conn: Conn, agenda_id: int, doc_id: int, title: str, user: dict) -> None:
    log_agenda_event(conn, agenda_id, "late_file_added", user["username"], title)
    record_audit(
        user["username"], "agenda.late_file_added", "agenda_documents", doc_id,
        f"Added the file '{title}' to published agenda #{agenda_id}", conn=conn,
    )
    packet_queue.add(conn, agenda_id)


def note_late_file_removed(conn: Conn, agenda_id: int, title: str, user: dict) -> None:
    """For the agenda's own log. Whoever deletes a file writes the audit record."""
    log_agenda_event(conn, agenda_id, "late_file_removed", user["username"], title)
    packet_queue.add(conn, agenda_id)


@router.post(
    "/{agenda_id}/late-items", status_code=201, response_model=AgendaDetailOut, response_model_exclude_unset=True,
)
def add_late_item(agenda_id: int, body: ItemIn, user: dict = Depends(get_staff_user)):
    """Add an item to a published agenda. Answers the agenda, with the ID of the new item."""
    with pool.connection() as conn, conn.transaction():
        agenda = queries.lock_agenda(conn, agenda_id)
        if not agenda:
            raise HTTPException(status_code=404, detail="Agenda not found")
        if not is_council_finalized(conn, agenda_id):
            raise HTTPException(status_code=409, detail="This agenda is not published yet. Add the item in the usual way.")
        _require_meeting_ahead(conn, agenda)
        require_minutes_unlocked(agenda, user)
        reason = ask_first(
            "late-item", f"Add “{body.title}” to the published agenda?", button="Add Late Item",
            because=[
                "Residents can read it at once, and the agenda is marked Amended.",
                "Check your city's rules about adding items after the notice was posted.",
                "Only an administrator can take it off again.",
                who_is_emailed(conn, TOPIC),
            ],
            reason="Why it is added after publishing",
        )
        late = body.model_copy(update={"revision_status": "addendum"})
        item_id = insert_new_item(conn, agenda_id, late, added_late_at=NOW)
        log_agenda_event(conn, agenda_id, "late_item_added", user["username"], f"{body.title}: {reason}")
        record_audit(
            user["username"], "agenda.late_item_added", "agendas", agenda_id,
            f"Added “{body.title}” to the published agenda '{agenda['title']}'. Reason: {reason}", conn=conn,
        )
        packet_queue.add(conn, agenda_id)
        tell_of_change(
            conn, agenda, "Item Added to Meeting Agenda",
            f"“{body.title}” was added to the published agenda for {agenda['body']} ({agenda['title']}).",
        )
        return {**loaded_agenda(conn, agenda_id), "new_item_id": item_id}
