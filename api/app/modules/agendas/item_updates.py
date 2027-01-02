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

"""Changing one agenda item: its wording, its recorded outcome and its place on the agenda."""
import json

from fastapi import APIRouter, Depends

from ...audit import record_audit
from ...db import pool
from ...db.rows import Conn, Row
from ...refusals import NotFound, Refusal
from . import item_queries, queries
from .finality import is_final, require_minutes_unlocked
from .helpers import load_agenda, log_agenda_event, touch_agenda
from .listings import seat_count
from .models import ItemPatch
from .own_boards import get_agenda_manager
from .vote_rules import require_sound_vote
from .staff_answers import AgendaDetailOut

router = APIRouter()

_MINUTES_FIELDS = (
    "minutes_action", "minutes_motion_by", "minutes_second_by", "minutes_vote", "minutes_notes", "minutes_roll_call",
    "minutes_vote_needed",
)
_TEXT_FIELDS = (
    "title", "description", "section", "presenter", "recommended_motion", "fiscal_impact",
    "minutes_action", "minutes_motion_by", "minutes_second_by", "minutes_vote", "minutes_notes",
    "video_timestamp", "ordinance_number",
)
_STORED_FIELDS = (*_TEXT_FIELDS, "revision_status", "minutes_roll_call", "minutes_vote_needed")
# A change to any of these amends the agenda, not only its minutes.
_AGENDA_FIELDS = (
    "title", "description", "section", "presenter", "recommended_motion", "fiscal_impact", "revision_status",
    "position", "direction",
)


def _sent(body: ItemPatch, names: tuple[str, ...]) -> bool:
    return any(getattr(body, name) is not None for name in names)


def _lock_item(conn: Conn, agenda_id: int, item_id: int) -> tuple[Row, Row]:
    ag_row = item_queries.lock_agenda_state(conn, agenda_id)
    if not ag_row:
        raise NotFound("Agenda not found")
    cur = item_queries.lock_item_to_change(conn, agenda_id, item_id)
    if not cur:
        raise NotFound("Agenda item not found")
    return ag_row, cur


def _changed_columns(body: ItemPatch) -> dict:
    roll_call_json = None
    if body.minutes_roll_call is not None:
        roll_call_json = json.dumps(body.minutes_roll_call)
    sent = {
        name: value.strip() if value is not None else None
        for name, value in ((name, getattr(body, name)) for name in _TEXT_FIELDS)
    }
    sent.update(
        revision_status=body.revision_status, minutes_roll_call=roll_call_json, minutes_vote_needed=body.minutes_vote_needed,
    )
    return {name: value for name, value in sent.items() if value is not None}


def _move_to_position(conn: Conn, agenda_id: int, item_id: int, position: int) -> None:
    ordered_ids = item_queries.item_ids_in_order(conn, agenda_id)
    if item_id not in ordered_ids:
        return
    ordered_ids.remove(item_id)
    target_idx = max(0, min(position - 1, len(ordered_ids)))
    ordered_ids.insert(target_idx, item_id)
    for idx, oid in enumerate(ordered_ids, start=1):
        item_queries.set_position(conn, oid, idx)


def _swap_with_neighbor(conn: Conn, agenda_id: int, item_id: int, pos: int, direction: str) -> None:
    neighbor = item_queries.neighbor_item(conn, agenda_id, pos, direction)
    if not neighbor:
        return
    item_queries.set_position(conn, item_id, neighbor["position"])
    item_queries.set_position(conn, neighbor["id"], pos)


def _record_change(conn: Conn, agenda_id: int, item_id: int, ag_row: Row, body: ItemPatch, user: dict) -> None:
    """Mark the agenda as changed, and log a change to a finalized agenda or to the minutes."""
    editing_minutes = _sent(body, _MINUTES_FIELDS)
    only_minutes = not _sent(body, _AGENDA_FIELDS)
    touch_agenda(conn, agenda_id, mark_amended=not only_minutes)
    if (is_final(conn, ag_row) and not only_minutes) or editing_minutes:
        action_label = "minutes_updated" if editing_minutes else "item_amended"
        log_agenda_event(conn, agenda_id, action_label, user["username"], f"Updated item #{item_id}")
        record_audit(
            user["username"],
            f"agenda.{action_label}",
            "agendas",
            str(agenda_id),
            f"Updated item #{item_id} on agenda #{agenda_id}",
            conn=conn,
        )


def _require_place_kept(conn: Conn, ag_row: Row, cur: Row, body: ItemPatch) -> None:
    """On a final agenda an item stays where it is: another section would list it under another heading."""
    moves = body.position is not None or body.direction is not None
    if (moves or (body.section is not None and body.section.strip() != cur["section"])) and is_final(conn, ag_row):
        raise Refusal(
            "This agenda is published, so its items keep their order and sections. An administrator can reopen it.",
        )


def change_item(conn: Conn, agenda_id: int, item_id: int, body: ItemPatch, user: dict) -> None:
    """Change one item in the caller's transaction, for the screen and the assistant alike."""
    ag_row, cur = _lock_item(conn, agenda_id, item_id)
    # The approved minutes print each item's title, section and order as well as its outcome.
    # Video timestamps only link to the recording, so they can still be set.
    if body.model_dump(exclude={"video_timestamp"}, exclude_none=True):
        require_minutes_unlocked(ag_row, user)
    _require_place_kept(conn, ag_row, cur, body)
    require_sound_vote(body, cur, lambda: seat_count(conn, ag_row["body"]))

    if _sent(body, _STORED_FIELDS):
        queries.update_item(conn, item_id, _changed_columns(body))

    if body.position is not None:
        _move_to_position(conn, agenda_id, item_id, body.position)
    elif body.direction in ("up", "down"):
        _swap_with_neighbor(conn, agenda_id, item_id, cur["position"], body.direction)

    _record_change(conn, agenda_id, item_id, ag_row, body, user)


@router.patch("/{agenda_id}/items/{item_id}", response_model=AgendaDetailOut, response_model_exclude_unset=True)
def update_item(
    agenda_id: int, item_id: int, body: ItemPatch, user: dict = Depends(get_agenda_manager)
):
    with pool.connection() as conn, conn.transaction():
        change_item(conn, agenda_id, item_id, body, user)
        return load_agenda(conn, agenda_id)
