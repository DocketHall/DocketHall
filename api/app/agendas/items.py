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

"""Staff agenda management and supporting document object storage."""
"""Agendas sub-router module."""
import json
import logging
import os
import uuid

from fastapi import APIRouter, Depends, HTTPException
from psycopg import sql

from ..auth import require_not_demo_mode
from ..db import pool
from ..tenancy import tenant_object_key
from .models import *  # noqa: F401,F403
from .schema import (
    CopySource,
    _bucket,
    _remove_storage_objects,
    _storage,
)
from .helpers import *  # noqa: F401,F403
from .helpers import (
    _load_agenda,
    _log_agenda_event,
    _renumber_items,
    _require_agenda_not_finalized,
    _touch_agenda,
)

router = APIRouter()
logger = logging.getLogger(__name__)



@router.post("/{agenda_id}/items", status_code=201)
def add_item(agenda_id: int, body: ItemIn, _: dict = Depends(get_staff_user)):
    title = body.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Item title is required")
    with pool.connection() as conn:
        _require_agenda_not_finalized(conn, agenda_id)
        next_pos = conn.execute(
            "SELECT COALESCE(MAX(position), 0) + 1 FROM agenda_items WHERE agenda_id = %s",
            (agenda_id,),
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO agenda_items "
            "(agenda_id, position, title, description, section, presenter, recommended_motion, fiscal_impact, revision_status) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (
                agenda_id,
                next_pos,
                title,
                body.description.strip(),
                body.section.strip(),
                body.presenter.strip(),
                body.recommended_motion.strip(),
                body.fiscal_impact.strip(),
                body.revision_status,
            ),
        )
        _touch_agenda(conn, agenda_id)
        return _load_agenda(conn, agenda_id)



@router.post("/{agenda_id}/items/reorder")
def reorder_items(
    agenda_id: int, body: ReorderItemsIn, _: dict = Depends(get_staff_user)
):
    with pool.connection() as conn:
        _require_agenda_not_finalized(conn, agenda_id)
        existing = [
            r[0]
            for r in conn.execute(
                "SELECT id FROM agenda_items WHERE agenda_id = %s", (agenda_id,)
            ).fetchall()
        ]
        if not existing:
            raise HTTPException(status_code=404, detail="Agenda not found or has no items")
        if set(body.item_ids) != set(existing) or len(body.item_ids) != len(existing):
            raise HTTPException(status_code=400, detail="item_ids must match all items on this agenda")
        for idx, iid in enumerate(body.item_ids, start=1):
            conn.execute(
                "UPDATE agenda_items SET position = %s WHERE id = %s", (idx, iid)
            )
        _touch_agenda(conn, agenda_id)
        return _load_agenda(conn, agenda_id)



@router.patch("/{agenda_id}/items/{item_id}")
def update_item(
    agenda_id: int, item_id: int, body: ItemPatch, _: dict = Depends(get_staff_user)
):
    only_minutes = (
        body.title is None and body.description is None and body.section is None
        and body.presenter is None and body.recommended_motion is None
        and body.fiscal_impact is None and body.revision_status is None
        and body.position is None and body.direction is None
    )
    with pool.connection() as conn:
        if not only_minutes:
            _require_agenda_not_finalized(conn, agenda_id)
        cur = conn.execute(
            "SELECT id, position FROM agenda_items WHERE id = %s AND agenda_id = %s",
            (item_id, agenda_id),
        ).fetchone()
        if not cur:
            raise HTTPException(status_code=404, detail="Agenda item not found")

        if any(
            v is not None
            for v in (
                body.title,
                body.description,
                body.section,
                body.presenter,
                body.recommended_motion,
                body.fiscal_impact,
                body.revision_status,
                body.minutes_action,
                body.minutes_motion_by,
                body.minutes_second_by,
                body.minutes_vote,
                body.minutes_notes,
                body.video_timestamp,
                body.minutes_roll_call,
                body.ordinance_number,
            )
        ):
            roll_call_json = None
            if body.minutes_roll_call is not None:
                cleaned_rc = [
                    {
                        "member": str(entry.get("member") or "").strip(),
                        "vote": str(entry.get("vote") or "").strip().lower(),
                    }
                    for entry in body.minutes_roll_call
                    if str(entry.get("member") or "").strip()
                    and str(entry.get("vote") or "").strip().lower() in {"aye", "nay", "abstain", "absent"}
                ]
                roll_call_json = json.dumps(cleaned_rc)
            conn.execute(
                "UPDATE agenda_items SET "
                "title = COALESCE(%s, title), "
                "description = COALESCE(%s, description), "
                "section = COALESCE(%s, section), "
                "presenter = COALESCE(%s, presenter), "
                "recommended_motion = COALESCE(%s, recommended_motion), "
                "fiscal_impact = COALESCE(%s, fiscal_impact), "
                "revision_status = COALESCE(%s, revision_status), "
                "minutes_action = COALESCE(%s, minutes_action), "
                "minutes_motion_by = COALESCE(%s, minutes_motion_by), "
                "minutes_second_by = COALESCE(%s, minutes_second_by), "
                "minutes_vote = COALESCE(%s, minutes_vote), "
                "minutes_notes = COALESCE(%s, minutes_notes), "
                "video_timestamp = COALESCE(%s, video_timestamp), "
                "minutes_roll_call = COALESCE(%s::jsonb, minutes_roll_call), "
                "ordinance_number = COALESCE(%s, ordinance_number) "
                "WHERE id = %s",
                (
                    body.title.strip() if body.title is not None else None,
                    body.description.strip() if body.description is not None else None,
                    body.section.strip() if body.section is not None else None,
                    body.presenter.strip() if body.presenter is not None else None,
                    body.recommended_motion.strip() if body.recommended_motion is not None else None,
                    body.fiscal_impact.strip() if body.fiscal_impact is not None else None,
                    body.revision_status,
                    body.minutes_action.strip() if body.minutes_action is not None else None,
                    body.minutes_motion_by.strip() if body.minutes_motion_by is not None else None,
                    body.minutes_second_by.strip() if body.minutes_second_by is not None else None,
                    body.minutes_vote.strip() if body.minutes_vote is not None else None,
                    body.minutes_notes.strip() if body.minutes_notes is not None else None,
                    body.video_timestamp.strip() if body.video_timestamp is not None else None,
                    roll_call_json,
                    body.ordinance_number.strip() if body.ordinance_number is not None else None,
                    item_id,
                ),
            )

        if body.position is not None:
            ordered_ids = [
                r[0]
                for r in conn.execute(
                    "SELECT id FROM agenda_items WHERE agenda_id = %s ORDER BY position, id",
                    (agenda_id,),
                ).fetchall()
            ]
            if item_id in ordered_ids:
                ordered_ids.remove(item_id)
                target_idx = max(0, min(body.position - 1, len(ordered_ids)))
                ordered_ids.insert(target_idx, item_id)
                for idx, oid in enumerate(ordered_ids, start=1):
                    conn.execute(
                        "UPDATE agenda_items SET position = %s WHERE id = %s",
                        (idx, oid),
                    )
        elif body.direction in ("up", "down"):
            pos = cur[1]
            cmp_sql = sql.SQL("<") if body.direction == "up" else sql.SQL(">")
            order_sql = sql.SQL("DESC") if body.direction == "up" else sql.SQL("ASC")
            neighbor = conn.execute(
                sql.SQL(
                    "SELECT id, position FROM agenda_items "
                    "WHERE agenda_id = %s AND position {} %s ORDER BY position {} LIMIT 1"
                ).format(cmp_sql, order_sql),
                (agenda_id, pos),
            ).fetchone()
            if neighbor:
                conn.execute(
                    "UPDATE agenda_items SET position = %s WHERE id = %s",
                    (neighbor[1], item_id),
                )
                conn.execute(
                    "UPDATE agenda_items SET position = %s WHERE id = %s",
                    (pos, neighbor[0]),
                )

        _touch_agenda(conn, agenda_id, mark_amended=not only_minutes)
        return _load_agenda(conn, agenda_id)


def _copy_item_to_agenda(conn, src_item_id: int, target_agenda_id: int, position: int) -> int:
    src = conn.execute(
        "SELECT title, description, section, presenter, recommended_motion, fiscal_impact, revision_status "
        "FROM agenda_items WHERE id = %s",
        (src_item_id,),
    ).fetchone()
    new_item_id = conn.execute(
        "INSERT INTO agenda_items "
        "(agenda_id, position, title, description, section, presenter, recommended_motion, fiscal_impact, revision_status) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (target_agenda_id, position, src[0], src[1], src[2], src[3], src[4], src[5], src[6]),
    ).fetchone()[0]
    docs = conn.execute(
        "SELECT position, title, filename, content_type, size_bytes, sha256, object_key, uploaded_by "
        "FROM agenda_documents WHERE agenda_item_id = %s ORDER BY position, id",
        (src_item_id,),
    ).fetchall()
    for d in docs:
        old_key = d[6]
        ext = os.path.splitext(d[2])[1].lower()
        new_key = tenant_object_key(f"agendas/{target_agenda_id}/{new_item_id}/{uuid.uuid4().hex}{ext}")
        _storage().copy_object(_bucket(), new_key, CopySource(_bucket(), old_key))
        conn.execute(
            "INSERT INTO agenda_documents "
            "(agenda_item_id, position, title, filename, content_type, size_bytes, sha256, object_key, uploaded_by) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (new_item_id, d[0], d[1], d[2], d[3], d[4], d[5], new_key, d[7]),
        )
    return new_item_id


@router.delete("/{agenda_id}/items/{item_id}")
def delete_item(agenda_id: int, item_id: int, _: dict = Depends(get_staff_user)):
    require_not_demo_mode("Deleting agenda items")
    with pool.connection() as conn:
        _require_agenda_not_finalized(conn, agenda_id)
        keys = [
            r[0]
            for r in conn.execute(
                "SELECT object_key FROM agenda_documents WHERE agenda_item_id = %s",
                (item_id,),
            ).fetchall()
        ]
        row = conn.execute(
            "DELETE FROM agenda_items WHERE id = %s AND agenda_id = %s RETURNING id",
            (item_id, agenda_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Agenda item not found")
        _renumber_items(conn, agenda_id)
        _touch_agenda(conn, agenda_id)
        agenda = _load_agenda(conn, agenda_id)
    _remove_storage_objects(keys)
    return agenda


@router.post("/{agenda_id}/items/{item_id}/move")
def move_item(
    agenda_id: int,
    item_id: int,
    body: MoveItemIn,
    user: dict = Depends(get_staff_user),
):
    if body.target_agenda_id == agenda_id:
        raise HTTPException(status_code=400, detail="Item is already on this agenda")
    with pool.connection() as conn:
        item = conn.execute(
            "SELECT title FROM agenda_items WHERE id = %s AND agenda_id = %s",
            (item_id, agenda_id),
        ).fetchone()
        if not item:
            raise HTTPException(status_code=404, detail="Agenda item not found")
        target = conn.execute(
            "SELECT title FROM agendas WHERE id = %s", (body.target_agenda_id,)
        ).fetchone()
        if not target:
            raise HTTPException(status_code=404, detail="Target agenda not found")
        _require_agenda_not_finalized(conn, body.target_agenda_id, "Target agenda not found")
        if not body.copy:
            _require_agenda_not_finalized(conn, agenda_id)
        next_pos = conn.execute(
            "SELECT COALESCE(MAX(position), 0) + 1 FROM agenda_items WHERE agenda_id = %s",
            (body.target_agenda_id,),
        ).fetchone()[0]
        if body.copy:
            _copy_item_to_agenda(conn, item_id, body.target_agenda_id, next_pos)
            _touch_agenda(conn, body.target_agenda_id)
            _log_agenda_event(conn, agenda_id, f'copied item "{item[0]}" to {target[0]}', user["username"])
            _log_agenda_event(conn, body.target_agenda_id, f'received copy of item "{item[0]}"', user["username"])
        else:
            conn.execute(
                "UPDATE agenda_items SET agenda_id = %s, position = %s WHERE id = %s",
                (body.target_agenda_id, next_pos, item_id),
            )
            _renumber_items(conn, agenda_id)
            _touch_agenda(conn, agenda_id)
            _touch_agenda(conn, body.target_agenda_id)
            _log_agenda_event(conn, agenda_id, f'moved item "{item[0]}" to {target[0]}', user["username"])
            _log_agenda_event(conn, body.target_agenda_id, f'received item "{item[0]}"', user["username"])
        return _load_agenda(conn, agenda_id)


@router.post("/{agenda_id}/items/{item_id}/move-to-backlog")
def move_item_to_backlog(
    agenda_id: int,
    item_id: int,
    body: MoveToBacklogIn | None = None,
    user: dict = Depends(get_staff_user),
):
    with pool.connection() as conn:
        ag = conn.execute("SELECT body FROM agendas WHERE id = %s", (agenda_id,)).fetchone()
        if not ag:
            raise HTTPException(status_code=404, detail="Agenda not found")
        _require_agenda_not_finalized(conn, agenda_id)
        it = conn.execute(
            "SELECT title FROM agenda_items WHERE id = %s AND agenda_id = %s",
            (item_id, agenda_id),
        ).fetchone()
        if not it:
            raise HTTPException(status_code=404, detail="Agenda item not found")
        next_pos = conn.execute(
            "SELECT COALESCE(MAX(position), 0) + 1 FROM agenda_items WHERE agenda_id IS NULL"
        ).fetchone()[0]
        target_body = (body.target_body.strip() if body and body.target_body is not None else ag[0])
        target_date = body.target_date if body else None
        conn.execute(
            "UPDATE agenda_items SET agenda_id = NULL, position = %s, target_body = %s, target_date = %s WHERE id = %s",
            (next_pos, target_body, target_date, item_id),
        )
        _renumber_items(conn, agenda_id)
        _touch_agenda(conn, agenda_id)
        _log_agenda_event(conn, agenda_id, f'moved item "{it[0]}" to backlog', user["username"])
        return _load_agenda(conn, agenda_id)


@router.post("/{agenda_id}/sections/move")
def move_section(
    agenda_id: int,
    body: MoveSectionIn,
    user: dict = Depends(get_staff_user),
):
    section_name = body.section.strip()
    if not section_name:
        raise HTTPException(status_code=400, detail="Section name is required")
    if body.target_agenda_id == agenda_id:
        raise HTTPException(status_code=400, detail="Section is already on this agenda")
    with pool.connection() as conn:
        target = conn.execute(
            "SELECT title FROM agendas WHERE id = %s", (body.target_agenda_id,)
        ).fetchone()
        if not target:
            raise HTTPException(status_code=404, detail="Target agenda not found")
        _require_agenda_not_finalized(conn, body.target_agenda_id, "Target agenda not found")
        if not body.copy:
            _require_agenda_not_finalized(conn, agenda_id)
        rows = conn.execute(
            "SELECT id FROM agenda_items WHERE agenda_id = %s AND section = %s ORDER BY position, id",
            (agenda_id, section_name),
        ).fetchall()
        if not rows:
            raise HTTPException(status_code=404, detail="Section not found on this agenda")
        next_pos = conn.execute(
            "SELECT COALESCE(MAX(position), 0) + 1 FROM agenda_items WHERE agenda_id = %s",
            (body.target_agenda_id,),
        ).fetchone()[0]
        if body.copy:
            for offset, (iid,) in enumerate(rows):
                _copy_item_to_agenda(conn, iid, body.target_agenda_id, next_pos + offset)
            _touch_agenda(conn, body.target_agenda_id)
            _log_agenda_event(
                conn,
                agenda_id,
                f'copied section "{section_name}" ({len(rows)} item(s)) to {target[0]}',
                user["username"],
            )
            _log_agenda_event(
                conn,
                body.target_agenda_id,
                f'received copy of section "{section_name}" ({len(rows)} item(s))',
                user["username"],
            )
        else:
            for offset, (iid,) in enumerate(rows):
                conn.execute(
                    "UPDATE agenda_items SET agenda_id = %s, position = %s WHERE id = %s",
                    (body.target_agenda_id, next_pos + offset, iid),
                )
            _renumber_items(conn, agenda_id)
            _touch_agenda(conn, agenda_id)
            _touch_agenda(conn, body.target_agenda_id)
            _log_agenda_event(
                conn,
                agenda_id,
                f'moved section "{section_name}" ({len(rows)} item(s)) to {target[0]}',
                user["username"],
            )
            _log_agenda_event(
                conn,
                body.target_agenda_id,
                f'received section "{section_name}" ({len(rows)} item(s))',
                user["username"],
            )
        return _load_agenda(conn, agenda_id)


