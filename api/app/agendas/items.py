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

from ..auth.config import require_not_demo_mode
from ..audit import record_audit
from ..db import pool
from ..rows import Row
from ..tenancy import tenant_object_key
from .helpers import (
    clear_item_minutes,
    load_agenda,
    log_agenda_event,
    next_item_position,
    renumber_items,
    require_agenda_not_finalized,
    require_minutes_editable,
    touch_agenda,
    get_staff_user,
)
from .models import (
    ItemIn,
    ItemPatch,
    MoveItemIn,
    MoveSectionIn,
    MoveToBacklogIn,
    ReorderItemsIn,
)
from .schema import (
    CopySource,
    document_bucket,
    remove_storage_objects,
    document_storage,
)

router = APIRouter()
logger = logging.getLogger(__name__)



@router.post("/{agenda_id}/items", status_code=201)
def add_item(agenda_id: int, body: ItemIn, user: dict = Depends(get_staff_user)):
    title = body.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Item title is required")
    with pool.connection() as conn:
        require_agenda_not_finalized(conn, agenda_id)
        require_minutes_editable(conn, agenda_id, user)
        next_pos = next_item_position(conn, agenda_id, body.section.strip())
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
        touch_agenda(conn, agenda_id)
        return load_agenda(conn, agenda_id)



@router.post("/{agenda_id}/items/reorder")
def reorder_items(
    agenda_id: int, body: ReorderItemsIn, user: dict = Depends(get_staff_user)
):
    with pool.connection() as conn, conn.transaction():
        require_agenda_not_finalized(conn, agenda_id)
        require_minutes_editable(conn, agenda_id, user)
        existing = [
            r["id"]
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
        touch_agenda(conn, agenda_id)
        return load_agenda(conn, agenda_id)



@router.patch("/{agenda_id}/items/{item_id}")
def update_item(  # noqa: C901
    agenda_id: int, item_id: int, body: ItemPatch, user: dict = Depends(get_staff_user)
):
    with pool.connection() as conn, conn.transaction():
        ag_row = conn.execute(
            "SELECT status, finalized_at, minutes_status FROM agendas WHERE id = %s FOR UPDATE",
            (agenda_id,),
        ).fetchone()
        if not ag_row:
            raise HTTPException(status_code=404, detail="Agenda not found")
        cur = conn.execute(
            "SELECT id, position FROM agenda_items WHERE id = %s AND agenda_id = %s FOR UPDATE",
            (item_id, agenda_id),
        ).fetchone()
        if not cur:
            raise HTTPException(status_code=404, detail="Agenda item not found")

        editing_minutes = any(
            v is not None
            for v in (
                body.minutes_action,
                body.minutes_motion_by,
                body.minutes_second_by,
                body.minutes_vote,
                body.minutes_notes,
                body.minutes_roll_call,
            )
        )
        # The approved minutes print each item's title, section and order as well as its outcome.
        # Video timestamps only link to the recording, so they can still be set.
        changes_record = bool(body.model_dump(exclude={"video_timestamp"}, exclude_none=True))
        if ag_row["minutes_status"] == "approved" and changes_record and user.get("role") != "admin":
            raise HTTPException(status_code=403, detail="Only an administrator can modify approved minutes")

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
                r["id"]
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
            pos = cur["position"]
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
                    (neighbor["position"], item_id),
                )
                conn.execute(
                    "UPDATE agenda_items SET position = %s WHERE id = %s",
                    (pos, neighbor["id"]),
                )

        only_minutes = (
            body.title is None and body.description is None and body.section is None
            and body.presenter is None and body.recommended_motion is None
            and body.fiscal_impact is None and body.revision_status is None
            and body.position is None and body.direction is None
        )
        is_finalized = bool(ag_row["finalized_at"] is not None or (ag_row["status"] or "").lower().startswith("finalized"))
        touch_agenda(conn, agenda_id, mark_amended=not only_minutes)
        if (is_finalized and not only_minutes) or editing_minutes:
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
        return load_agenda(conn, agenda_id)


def fetch_copy_sources(conn, item_ids: list[int]) -> list[tuple[Row, list[Row]]]:
    """Read source items and their attached document metadata for out-of-connection S3 copying."""
    sources: list[tuple[Row, list[Row]]] = []
    for src_item_id in item_ids:
        src = conn.execute(
            "SELECT title, description, section, presenter, recommended_motion, fiscal_impact, revision_status "
            "FROM agenda_items WHERE id = %s",
            (src_item_id,),
        ).fetchone()
        if not src:
            raise HTTPException(status_code=404, detail="Agenda item not found")
        docs = conn.execute(
            "SELECT position, title, filename, content_type, size_bytes, sha256, object_key, uploaded_by, alt_text "
            "FROM agenda_documents WHERE agenda_item_id = %s ORDER BY position, id",
            (src_item_id,),
        ).fetchall()
        sources.append((src, docs))
    return sources


def copy_sources_in_storage(
    sources: list[tuple[Row, list[Row]]], target_agenda_id: int
) -> tuple[list[tuple[Row, list[dict]]], list[str]]:
    """Copy source attachment objects in S3 outside a DB connection; clean up on partial failure."""
    copied_keys: list[str] = []
    prepared: list[tuple[Row, list[dict]]] = []
    bucket = document_bucket()
    storage = document_storage()
    try:
        for src, docs in sources:
            new_docs: list[dict] = []
            for d in docs:
                old_key = d["object_key"]
                ext = os.path.splitext(d["filename"])[1].lower()
                new_key = tenant_object_key(f"agendas/{target_agenda_id}/copies/{uuid.uuid4().hex}{ext}")
                storage.copy_object(bucket, new_key, CopySource(bucket, old_key))
                copied_keys.append(new_key)
                new_docs.append({**dict(zip(d.keys(), d, strict=True)), "object_key": new_key})
            prepared.append((src, new_docs))
    except Exception:
        if copied_keys:
            remove_storage_objects(copied_keys)
        raise
    return prepared, copied_keys


def insert_copied_item(
    conn, src: Row, new_docs: list[dict], target_agenda_id: int, position: int
) -> int:
    """Insert a copied agenda item and its pre-copied document rows inside a DB transaction."""
    new_item_id = conn.execute(
        "INSERT INTO agenda_items "
        "(agenda_id, position, title, description, section, presenter, recommended_motion, fiscal_impact, revision_status) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (
            target_agenda_id, position, src["title"], src["description"], src["section"], src["presenter"],
            src["recommended_motion"], src["fiscal_impact"], src["revision_status"],
        ),
    ).fetchone()["id"]
    for d in new_docs:
        conn.execute(
            "INSERT INTO agenda_documents "
            "(agenda_item_id, position, title, filename, content_type, size_bytes, sha256, object_key, uploaded_by, alt_text) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (
                new_item_id, d["position"], d["title"], d["filename"], d["content_type"], d["size_bytes"],
                d["sha256"], d["object_key"], d["uploaded_by"], d["alt_text"],
            ),
        )
    return new_item_id


@router.delete("/{agenda_id}/items/{item_id}")
def delete_item(agenda_id: int, item_id: int, user: dict = Depends(get_staff_user)):
    require_not_demo_mode("Deleting agenda items")
    with pool.connection() as conn, conn.transaction():
        require_agenda_not_finalized(conn, agenda_id)
        require_minutes_editable(conn, agenda_id, user)
        keys = [
            r["object_key"]
            for r in conn.execute(
                "SELECT object_key FROM agenda_documents WHERE agenda_item_id = %s FOR UPDATE",
                (item_id,),
            ).fetchall()
        ]
        row = conn.execute(
            "DELETE FROM agenda_items WHERE id = %s AND agenda_id = %s RETURNING id, title",
            (item_id, agenda_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Agenda item not found")
        renumber_items(conn, agenda_id)
        touch_agenda(conn, agenda_id)
        record_audit(
            user["username"],
            "agenda.item_deleted",
            "agenda_items",
            item_id,
            f"Deleted item '{row['title']}' from agenda #{agenda_id}",
            conn=conn,
        )
        agenda = load_agenda(conn, agenda_id)
    remove_storage_objects(keys)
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
    if body.copy:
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
            require_agenda_not_finalized(conn, body.target_agenda_id, "Target agenda not found")
            require_minutes_editable(conn, body.target_agenda_id, user)
            sources = fetch_copy_sources(conn, [item_id])

        prepared, copied_keys = copy_sources_in_storage(sources, body.target_agenda_id)
        try:
            with pool.connection() as conn, conn.transaction():
                require_agenda_not_finalized(conn, body.target_agenda_id, "Target agenda not found")
                require_minutes_editable(conn, body.target_agenda_id, user)
                next_pos = conn.execute(
                    "SELECT COALESCE(MAX(position), 0) + 1 FROM agenda_items WHERE agenda_id = %s",
                    (body.target_agenda_id,),
                ).fetchone()[0]
                src, new_docs = prepared[0]
                insert_copied_item(conn, src, new_docs, body.target_agenda_id, next_pos)
                touch_agenda(conn, body.target_agenda_id)
                log_agenda_event(conn, agenda_id, f'copied item "{item["title"]}" to {target["title"]}', user["username"])
                log_agenda_event(conn, body.target_agenda_id, f'received copy of item "{item["title"]}"', user["username"])
                return load_agenda(conn, agenda_id)
        except Exception:
            if copied_keys:
                remove_storage_objects(copied_keys)
            raise

    with pool.connection() as conn, conn.transaction():
        conn.execute(
            "SELECT id FROM agendas WHERE id IN (%s, %s) ORDER BY id FOR UPDATE",
            (agenda_id, body.target_agenda_id),
        ).fetchall()
        item = conn.execute(
            "SELECT title FROM agenda_items WHERE id = %s AND agenda_id = %s FOR UPDATE",
            (item_id, agenda_id),
        ).fetchone()
        if not item:
            raise HTTPException(status_code=404, detail="Agenda item not found")
        target = conn.execute(
            "SELECT title FROM agendas WHERE id = %s", (body.target_agenda_id,)
        ).fetchone()
        if not target:
            raise HTTPException(status_code=404, detail="Target agenda not found")
        require_agenda_not_finalized(conn, body.target_agenda_id, "Target agenda not found")
        require_minutes_editable(conn, body.target_agenda_id, user)
        require_agenda_not_finalized(conn, agenda_id)
        require_minutes_editable(conn, agenda_id, user)
        next_pos = conn.execute(
            "SELECT COALESCE(MAX(position), 0) + 1 FROM agenda_items WHERE agenda_id = %s",
            (body.target_agenda_id,),
        ).fetchone()[0]
        cleared = clear_item_minutes(conn, item_id)
        conn.execute(
            "UPDATE agenda_items SET agenda_id = %s, position = %s WHERE id = %s",
            (body.target_agenda_id, next_pos, item_id),
        )
        renumber_items(conn, agenda_id)
        touch_agenda(conn, agenda_id)
        touch_agenda(conn, body.target_agenda_id)
        log_agenda_event(conn, agenda_id, f'moved item "{item["title"]}" to {target["title"]}', user["username"], cleared)
        log_agenda_event(conn, body.target_agenda_id, f'received item "{item["title"]}"', user["username"])
        return load_agenda(conn, agenda_id)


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
        require_agenda_not_finalized(conn, agenda_id)
        require_minutes_editable(conn, agenda_id, user)
        it = conn.execute(
            "SELECT title FROM agenda_items WHERE id = %s AND agenda_id = %s",
            (item_id, agenda_id),
        ).fetchone()
        if not it:
            raise HTTPException(status_code=404, detail="Agenda item not found")
        next_pos = conn.execute(
            "SELECT COALESCE(MAX(position), 0) + 1 FROM agenda_items WHERE agenda_id IS NULL"
        ).fetchone()[0]
        target_body = (body.target_body.strip() if body and body.target_body is not None else ag["body"])
        target_date = body.target_date if body else None
        cleared = clear_item_minutes(conn, item_id)
        conn.execute(
            "UPDATE agenda_items SET agenda_id = NULL, position = %s, target_body = %s, target_date = %s WHERE id = %s",
            (next_pos, target_body, target_date, item_id),
        )
        renumber_items(conn, agenda_id)
        touch_agenda(conn, agenda_id)
        log_agenda_event(conn, agenda_id, f'moved item "{it["title"]}" to backlog', user["username"], cleared)
        return load_agenda(conn, agenda_id)


@router.post("/{agenda_id}/sections/move")
def move_section(  # noqa: C901, PLR0915
    agenda_id: int,
    body: MoveSectionIn,
    user: dict = Depends(get_staff_user),
):
    section_name = body.section.strip()
    if not section_name:
        raise HTTPException(status_code=400, detail="Section name is required")
    if body.target_agenda_id == agenda_id:
        raise HTTPException(status_code=400, detail="Section is already on this agenda")
    if body.copy:
        with pool.connection() as conn:
            target = conn.execute(
                "SELECT title FROM agendas WHERE id = %s", (body.target_agenda_id,)
            ).fetchone()
            if not target:
                raise HTTPException(status_code=404, detail="Target agenda not found")
            require_agenda_not_finalized(conn, body.target_agenda_id, "Target agenda not found")
            require_minutes_editable(conn, body.target_agenda_id, user)
            rows = conn.execute(
                "SELECT id FROM agenda_items WHERE agenda_id = %s AND section = %s ORDER BY position, id",
                (agenda_id, section_name),
            ).fetchall()
            if not rows:
                raise HTTPException(status_code=404, detail="Section not found on this agenda")
            sources = fetch_copy_sources(conn, [r["id"] for r in rows])

        prepared, copied_keys = copy_sources_in_storage(sources, body.target_agenda_id)
        try:
            with pool.connection() as conn, conn.transaction():
                require_agenda_not_finalized(conn, body.target_agenda_id, "Target agenda not found")
                require_minutes_editable(conn, body.target_agenda_id, user)
                next_pos = conn.execute(
                    "SELECT COALESCE(MAX(position), 0) + 1 FROM agenda_items WHERE agenda_id = %s",
                    (body.target_agenda_id,),
                ).fetchone()[0]
                for offset, (src, new_docs) in enumerate(prepared):
                    insert_copied_item(conn, src, new_docs, body.target_agenda_id, next_pos + offset)
                touch_agenda(conn, body.target_agenda_id)
                log_agenda_event(
                    conn,
                    agenda_id,
                    f'copied section "{section_name}" ({len(rows)} item(s)) to {target["title"]}',
                    user["username"],
                )
                log_agenda_event(
                    conn,
                    body.target_agenda_id,
                    f'received copy of section "{section_name}" ({len(rows)} item(s))',
                    user["username"],
                )
                return load_agenda(conn, agenda_id)
        except Exception:
            if copied_keys:
                remove_storage_objects(copied_keys)
            raise

    with pool.connection() as conn, conn.transaction():
        conn.execute(
            "SELECT id FROM agendas WHERE id IN (%s, %s) ORDER BY id FOR UPDATE",
            (agenda_id, body.target_agenda_id),
        ).fetchall()
        target = conn.execute(
            "SELECT title FROM agendas WHERE id = %s", (body.target_agenda_id,)
        ).fetchone()
        if not target:
            raise HTTPException(status_code=404, detail="Target agenda not found")
        require_agenda_not_finalized(conn, body.target_agenda_id, "Target agenda not found")
        require_minutes_editable(conn, body.target_agenda_id, user)
        require_agenda_not_finalized(conn, agenda_id)
        require_minutes_editable(conn, agenda_id, user)
        rows = conn.execute(
            "SELECT id, title FROM agenda_items WHERE agenda_id = %s AND section = %s ORDER BY position, id FOR UPDATE",
            (agenda_id, section_name),
        ).fetchall()
        if not rows:
            raise HTTPException(status_code=404, detail="Section not found on this agenda")
        next_pos = conn.execute(
            "SELECT COALESCE(MAX(position), 0) + 1 FROM agenda_items WHERE agenda_id = %s",
            (body.target_agenda_id,),
        ).fetchone()[0]
        cleared = []
        for offset, r in enumerate(rows):
            iid, ititle = r["id"], r["title"]
            outcome = clear_item_minutes(conn, iid)
            if outcome:
                cleared.append(f'"{ititle}": {outcome}')
            conn.execute(
                "UPDATE agenda_items SET agenda_id = %s, position = %s WHERE id = %s",
                (body.target_agenda_id, next_pos + offset, iid),
            )
        renumber_items(conn, agenda_id)
        touch_agenda(conn, agenda_id)
        touch_agenda(conn, body.target_agenda_id)
        log_agenda_event(
            conn,
            agenda_id,
            f'moved section "{section_name}" ({len(rows)} item(s)) to {target["title"]}',
            user["username"],
            " | ".join(cleared),
        )
        log_agenda_event(
            conn,
            body.target_agenda_id,
            f'received section "{section_name}" ({len(rows)} item(s))',
            user["username"],
        )
        return load_agenda(conn, agenda_id)
