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

"""Further motions on an item, each with its own mover, second and vote: one to adopt an ordinance, one to publish a summary."""
import json

from fastapi import APIRouter, Depends

from ...audit import record_audit
from ...auth.config import require_not_demo_mode
from ...db import pool
from ...db.rows import Conn, Row
from ...refusals import NotFound
from ...saving.ask_first import ask_to_delete
from . import item_queries, motion_queries
from .finality import require_minutes_unlocked
from .helpers import load_agenda, log_agenda_event, touch_agenda
from .listings import seat_count
from .models import MotionIn, MotionPatch
from .own_boards import get_agenda_manager
from .staff_answers import AgendaDetailOut
from .vote_rules import require_sound_vote

router = APIRouter()


def _lock_item_for_minutes(conn: Conn, agenda_id: int, item_id: int, user: dict) -> Row:
    """Lock the agenda and the item, and return the agenda, if this person may change its minutes."""
    agenda = item_queries.lock_agenda_state(conn, agenda_id)
    if not agenda or not item_queries.lock_item(conn, agenda_id, item_id):
        raise NotFound("Agenda item not found")
    require_minutes_unlocked(agenda, user)
    return agenda


def _lock_motion(conn: Conn, item_id: int, motion_id: int) -> Row:
    motion = motion_queries.lock_motion(conn, item_id, motion_id)
    if not motion:
        raise NotFound("Motion not found")
    return motion


def _columns(body: MotionIn | MotionPatch) -> dict:
    sent = body.model_dump(exclude_none=True)
    return {
        name: json.dumps(value) if name == "minutes_roll_call" else value.strip() for name, value in sent.items()
    }


def _record(conn: Conn, agenda_id: int, user: dict, note: str) -> None:
    touch_agenda(conn, agenda_id, mark_amended=False)
    log_agenda_event(conn, agenda_id, "minutes_updated", user["username"], note)
    record_audit(user["username"], "agenda.minutes_updated", "agendas", str(agenda_id), f"{note} on agenda #{agenda_id}", conn=conn)


@router.post(
    "/{agenda_id}/items/{item_id}/motions", status_code=201, response_model=AgendaDetailOut, response_model_exclude_unset=True,
)
def add_motion(agenda_id: int, item_id: int, body: MotionIn, user: dict = Depends(get_agenda_manager)):
    with pool.connection() as conn, conn.transaction():
        agenda = _lock_item_for_minutes(conn, agenda_id, item_id, user)
        require_sound_vote(body, {}, lambda: seat_count(conn, agenda["body"]))
        motion_id = motion_queries.add_motion(conn, item_id, _columns(body))
        _record(conn, agenda_id, user, f"Added motion #{motion_id} to item #{item_id}")
        return load_agenda(conn, agenda_id)


@router.patch(
    "/{agenda_id}/items/{item_id}/motions/{motion_id}", response_model=AgendaDetailOut, response_model_exclude_unset=True,
)
def update_motion(agenda_id: int, item_id: int, motion_id: int, body: MotionPatch, user: dict = Depends(get_agenda_manager)):
    with pool.connection() as conn, conn.transaction():
        agenda = _lock_item_for_minutes(conn, agenda_id, item_id, user)
        saved = _lock_motion(conn, item_id, motion_id)
        require_sound_vote(body, saved, lambda: seat_count(conn, agenda["body"]))
        if changes := _columns(body):
            motion_queries.update_motion(conn, motion_id, changes)
            _record(conn, agenda_id, user, f"Updated motion #{motion_id} of item #{item_id}")
        return load_agenda(conn, agenda_id)


@router.delete(
    "/{agenda_id}/items/{item_id}/motions/{motion_id}", response_model=AgendaDetailOut, response_model_exclude_unset=True,
)
def delete_motion(agenda_id: int, item_id: int, motion_id: int, user: dict = Depends(get_agenda_manager)):
    require_not_demo_mode("Deleting motions")
    # audit-exempt: _record calls record_audit()
    with pool.connection() as conn, conn.transaction():
        _lock_item_for_minutes(conn, agenda_id, item_id, user)
        motion = _lock_motion(conn, item_id, motion_id)
        ask_to_delete(f"the motion “{motion['motion']}”", because=["Its recorded vote goes too."] if motion["minutes_action"] else [])
        motion_queries.delete_motion(conn, motion_id)
        _record(conn, agenda_id, user, f"Deleted motion '{motion['motion']}' from item #{item_id}")
        return load_agenda(conn, agenda_id)
