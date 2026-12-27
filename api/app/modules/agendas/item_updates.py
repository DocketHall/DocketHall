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

from fastapi import APIRouter, Depends, HTTPException
from psycopg import sql

from ...audit import record_audit
from ...db import pool
from ...rows import Conn, Row
from . import queries
from .finality import is_final, require_minutes_unlocked
from .helpers import get_staff_user, load_agenda, log_agenda_event, touch_agenda
from .models import ItemBasis, ItemPatch
from .vote_rules import require_sound_vote

router = APIRouter()

_MINUTES_FIELDS = (
    "minutes_action", "minutes_motion_by", "minutes_second_by", "minutes_vote", "minutes_notes", "minutes_roll_call",
)
_TEXT_FIELDS = (
    "title", "description", "section", "presenter", "recommended_motion", "fiscal_impact",
    "minutes_action", "minutes_motion_by", "minutes_second_by", "minutes_vote", "minutes_notes",
    "video_timestamp", "ordinance_number",
)
_STORED_FIELDS = (*_TEXT_FIELDS, "revision_status", "minutes_roll_call")
# A change to any of these amends the agenda, not only its minutes.
_AGENDA_FIELDS = (
    "title", "description", "section", "presenter", "recommended_motion", "fiscal_impact", "revision_status",
    "position", "direction",
)


def _sent(body: ItemPatch, names: tuple[str, ...]) -> bool:
    return any(getattr(body, name) is not None for name in names)


def _lock_item(conn: Conn, agenda_id: int, item_id: int) -> tuple[Row, Row]:
    ag_row = conn.execute(
        "SELECT status, finalized_at, minutes_status FROM agendas WHERE id = %s FOR UPDATE",
        (agenda_id,),
    ).fetchone()
    if not ag_row:
        raise HTTPException(status_code=404, detail="Agenda not found")
    cur = conn.execute(
        "SELECT id, position, section, minutes_action, minutes_motion_by, minutes_second_by, minutes_vote, minutes_roll_call, "
        "       minutes_notes, ordinance_number "
        "FROM agenda_items WHERE id = %s AND agenda_id = %s FOR UPDATE",
        (item_id, agenda_id),
    ).fetchone()
    if not cur:
        raise HTTPException(status_code=404, detail="Agenda item not found")
    return ag_row, cur


def _roll_call_json(roll_call: list) -> str:
    cleaned_rc = [
        {
            "member": str(entry.get("member") or "").strip(),
            "vote": str(entry.get("vote") or "").strip().lower(),
        }
        for entry in roll_call
        if str(entry.get("member") or "").strip()
        and str(entry.get("vote") or "").strip().lower() in {"aye", "nay", "abstain", "absent"}
    ]
    return json.dumps(cleaned_rc)


CHANGED_SINCE = (
    "Someone else saved this item after you opened it, so your change was not saved. "
    "Reload the page to see what they recorded, then make your change again."
)


def _comparable(name: str, value: str | list | None) -> str | list:
    if name == "minutes_roll_call":
        return sorted((e["member"], e["vote"]) for e in json.loads(_roll_call_json(value if isinstance(value, list) else [])))
    return str(value or "").strip()


def _require_outcome_unchanged(body: ItemPatch, saved: Row) -> None:
    """Refuse (409) to write over what someone else recorded. Saving the same thing they did is no loss."""
    basis = body.based_on or ItemBasis()
    for name in ItemBasis.model_fields:
        new, was = getattr(body, name), getattr(basis, name)
        if new is None or was is None:
            continue
        now = _comparable(name, saved[name])
        if now not in (_comparable(name, was), _comparable(name, new)):
            raise HTTPException(status_code=409, detail=CHANGED_SINCE)


def _changed_columns(body: ItemPatch) -> dict:
    roll_call_json = None
    if body.minutes_roll_call is not None:
        roll_call_json = _roll_call_json(body.minutes_roll_call)
    sent = {
        name: value.strip() if value is not None else None
        for name, value in ((name, getattr(body, name)) for name in _TEXT_FIELDS)
    }
    sent.update(revision_status=body.revision_status, minutes_roll_call=roll_call_json)
    return {name: value for name, value in sent.items() if value is not None}


def _move_to_position(conn: Conn, agenda_id: int, item_id: int, position: int) -> None:
    ordered_ids = [
        r["id"]
        for r in conn.execute(
            "SELECT id FROM agenda_items WHERE agenda_id = %s ORDER BY position, id",
            (agenda_id,),
        ).fetchall()
    ]
    if item_id not in ordered_ids:
        return
    ordered_ids.remove(item_id)
    target_idx = max(0, min(position - 1, len(ordered_ids)))
    ordered_ids.insert(target_idx, item_id)
    for idx, oid in enumerate(ordered_ids, start=1):
        conn.execute(
            "UPDATE agenda_items SET position = %s WHERE id = %s",
            (idx, oid),
        )


def _swap_with_neighbor(conn: Conn, agenda_id: int, item_id: int, pos: int, direction: str) -> None:
    cmp_sql = sql.SQL("<") if direction == "up" else sql.SQL(">")
    order_sql = sql.SQL("DESC") if direction == "up" else sql.SQL("ASC")
    neighbor = conn.execute(
        sql.SQL(
            "SELECT id, position FROM agenda_items "
            "WHERE agenda_id = %s AND position {} %s ORDER BY position {} LIMIT 1"
        ).format(cmp_sql, order_sql),
        (agenda_id, pos),
    ).fetchone()
    if not neighbor:
        return
    conn.execute(
        "UPDATE agenda_items SET position = %s WHERE id = %s",
        (neighbor["position"], item_id),
    )
    conn.execute(
        "UPDATE agenda_items SET position = %s WHERE id = %s",
        (pos, neighbor["id"]),
    )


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
        raise HTTPException(
            status_code=400,
            detail="This agenda is finalized, so its items keep their order and sections. An administrator can reopen it.",
        )


def change_item(conn: Conn, agenda_id: int, item_id: int, body: ItemPatch, user: dict) -> None:
    """Change one item in the caller's transaction, for the screen and the assistant alike."""
    ag_row, cur = _lock_item(conn, agenda_id, item_id)
    # The approved minutes print each item's title, section and order as well as its outcome.
    # Video timestamps only link to the recording, so they can still be set.
    if body.model_dump(exclude={"video_timestamp", "based_on"}, exclude_none=True):
        require_minutes_unlocked(ag_row, user)
    _require_place_kept(conn, ag_row, cur, body)
    _require_outcome_unchanged(body, cur)
    require_sound_vote(body, cur)

    if _sent(body, _STORED_FIELDS):
        queries.update_item(conn, item_id, _changed_columns(body))

    if body.position is not None:
        _move_to_position(conn, agenda_id, item_id, body.position)
    elif body.direction in ("up", "down"):
        _swap_with_neighbor(conn, agenda_id, item_id, cur["position"], body.direction)

    _record_change(conn, agenda_id, item_id, ag_row, body, user)


@router.patch("/{agenda_id}/items/{item_id}")
def update_item(
    agenda_id: int, item_id: int, body: ItemPatch, user: dict = Depends(get_staff_user)
):
    with pool.connection() as conn, conn.transaction():
        change_item(conn, agenda_id, item_id, body, user)
        return load_agenda(conn, agenda_id)
