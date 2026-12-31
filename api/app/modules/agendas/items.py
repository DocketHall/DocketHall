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
import logging
import os
import uuid

from fastapi import APIRouter, Depends, HTTPException

from ...registry.file_use import remove_unused_files
from ...saving.ask_first import ask_to_delete
from ...auth.config import require_not_demo_mode
from ...audit import record_audit
from ...db import pool
from ...db.rows import Conn, Row, returned_row
from ...tenancy import tenant_object_key
from ...storage import document_bucket, document_storage, remove_storage_objects
from . import queries
from .finality import require_agenda_not_finalized, require_minutes_editable
from .services import add_item_to_agenda, remove_item
from .helpers import (
    clear_item_minutes,
    load_agenda,
    log_agenda_event,
    next_item_position,
    renumber_items,
    touch_agenda,
    get_staff_user,
)
from .models import (
    ItemIn,
    MoveItemIn,
    MoveSectionIn,
    MoveToBacklogIn,
    ReorderItemsIn,
)
from .schema import CopySource
from .scheduled import require_ready_if_scheduled
from ...text.words import counted
from .staff_answers import AgendaDetailOut

router = APIRouter()
logger = logging.getLogger(__name__)



@router.post("/{agenda_id}/items", status_code=201, response_model=AgendaDetailOut, response_model_exclude_unset=True)
def add_item(agenda_id: int, body: ItemIn, user: dict = Depends(get_staff_user)):
    with pool.connection() as conn:
        add_item_to_agenda(conn, agenda_id, body, user)
        return load_agenda(conn, agenda_id)



@router.post("/{agenda_id}/items/reorder", response_model=AgendaDetailOut, response_model_exclude_unset=True)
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



def fetch_copy_sources(conn: Conn, item_ids: list[int]) -> list[tuple[Row, list[Row]]]:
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
            "SELECT position, title, filename, content_type, size_bytes, sha256, object_key, uploaded_by, alt_text, accessibility_ok "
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
    conn: Conn, src: Row, new_docs: list[dict], target_agenda_id: int, position: int
) -> int:
    """Insert a copied agenda item and its pre-copied document rows inside a DB transaction."""
    new_item_id = queries.insert_item(conn, {
        "agenda_id": target_agenda_id,
        "position": position,
        **{
            name: src[name]
            for name in (
                "title", "description", "section", "presenter", "recommended_motion", "fiscal_impact", "revision_status",
            )
        },
    })
    for d in new_docs:
        conn.execute(
            "INSERT INTO agenda_documents "
            "(agenda_item_id, position, title, filename, content_type, size_bytes, sha256, object_key, uploaded_by, alt_text, accessibility_ok) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (
                new_item_id, d["position"], d["title"], d["filename"], d["content_type"], d["size_bytes"],
                d["sha256"], d["object_key"], d["uploaded_by"], d["alt_text"], d["accessibility_ok"],
            ),
        )
    return new_item_id


@router.delete("/{agenda_id}/items/{item_id}", response_model=AgendaDetailOut, response_model_exclude_unset=True)
def delete_item(agenda_id: int, item_id: int, user: dict = Depends(get_staff_user)):
    require_not_demo_mode("Deleting agenda items")
    with pool.connection() as conn, conn.transaction():
        require_agenda_not_finalized(conn, agenda_id)
        require_minutes_editable(conn, agenda_id, user)
        removed = remove_item(conn, agenda_id, item_id)
        if not removed:
            raise HTTPException(status_code=404, detail="Agenda item not found")
        title, keys = removed
        ask_to_delete(f"the item “{title}”", because=["Its documents go too."] if keys else [])
        record_audit(
            user["username"],
            "agenda.item_deleted",
            "agenda_items",
            item_id,
            f"Deleted item '{title}' from agenda #{agenda_id}",
            conn=conn,
        )
        agenda = load_agenda(conn, agenda_id)
    remove_unused_files(keys)
    return agenda


@router.post("/{agenda_id}/items/{item_id}/move", response_model=AgendaDetailOut, response_model_exclude_unset=True)
def move_item(
    agenda_id: int,
    item_id: int,
    body: MoveItemIn,
    user: dict = Depends(get_staff_user),
):
    if body.target_agenda_id == agenda_id:
        raise HTTPException(status_code=400, detail="Item is already on this agenda")
    if body.make_copy:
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
                src, new_docs = prepared[0]
                next_pos = next_item_position(conn, body.target_agenda_id, "", src["title"])
                copied_id = insert_copied_item(conn, src, new_docs, body.target_agenda_id, next_pos)
                require_ready_if_scheduled(conn, body.target_agenda_id, user, [copied_id])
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
        next_pos = next_item_position(conn, body.target_agenda_id, "", item["title"])
        cleared = clear_item_minutes(conn, item_id)
        conn.execute(
            "UPDATE agenda_items SET agenda_id = %s, position = %s WHERE id = %s",
            (body.target_agenda_id, next_pos, item_id),
        )
        require_ready_if_scheduled(conn, body.target_agenda_id, user, [item_id])
        renumber_items(conn, agenda_id)
        touch_agenda(conn, agenda_id)
        touch_agenda(conn, body.target_agenda_id)
        log_agenda_event(conn, agenda_id, f'moved item "{item["title"]}" to {target["title"]}', user["username"], cleared)
        log_agenda_event(conn, body.target_agenda_id, f'received item "{item["title"]}"', user["username"])
        return load_agenda(conn, agenda_id)


@router.post(
    "/{agenda_id}/items/{item_id}/move-to-backlog", response_model=AgendaDetailOut, response_model_exclude_unset=True,
)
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
        next_pos = returned_row(conn.execute(
            "SELECT COALESCE(MAX(position), 0) + 1 FROM agenda_items WHERE agenda_id IS NULL"
        ))[0]
        target_body = (body.target_body.strip() if body and body.target_body is not None else ag["body"])
        target_date = body.target_date if body else None
        cleared = clear_item_minutes(conn, item_id)
        conn.execute(
            # An item that came from the backlog keeps the day it was due, unless another is sent.
            "UPDATE agenda_items SET agenda_id = NULL, position = %s, target_body = %s, "
            "target_date = COALESCE(%s, target_date) WHERE id = %s",
            (next_pos, target_body, target_date, item_id),
        )
        renumber_items(conn, agenda_id)
        touch_agenda(conn, agenda_id)
        log_agenda_event(conn, agenda_id, f'moved item "{it["title"]}" to backlog', user["username"], cleared)
        return load_agenda(conn, agenda_id)


def _copy_section(agenda_id: int, target_agenda_id: int, section_name: str, user: dict) -> dict | None:
    with pool.connection() as conn:
        target = conn.execute(
            "SELECT title FROM agendas WHERE id = %s", (target_agenda_id,)
        ).fetchone()
        if not target:
            raise HTTPException(status_code=404, detail="Target agenda not found")
        require_agenda_not_finalized(conn, target_agenda_id, "Target agenda not found")
        require_minutes_editable(conn, target_agenda_id, user)
        rows = conn.execute(
            "SELECT id FROM agenda_items WHERE agenda_id = %s AND section = %s ORDER BY position, id",
            (agenda_id, section_name),
        ).fetchall()
        if not rows:
            raise HTTPException(status_code=404, detail="Section not found on this agenda")
        sources = fetch_copy_sources(conn, [r["id"] for r in rows])

    prepared, copied_keys = copy_sources_in_storage(sources, target_agenda_id)
    try:
        with pool.connection() as conn, conn.transaction():
            require_agenda_not_finalized(conn, target_agenda_id, "Target agenda not found")
            require_minutes_editable(conn, target_agenda_id, user)
            copied_ids = []
            for src, new_docs in prepared:
                next_pos = next_item_position(conn, target_agenda_id, "", src["title"])
                copied_ids.append(insert_copied_item(conn, src, new_docs, target_agenda_id, next_pos))
            require_ready_if_scheduled(conn, target_agenda_id, user, copied_ids)
            touch_agenda(conn, target_agenda_id)
            log_agenda_event(
                conn,
                agenda_id,
                f'copied section "{section_name}" ({counted(len(rows), 'item')}) to {target["title"]}',
                user["username"],
            )
            log_agenda_event(
                conn,
                target_agenda_id,
                f'received copy of section "{section_name}" ({counted(len(rows), 'item')})',
                user["username"],
            )
            return load_agenda(conn, agenda_id)
    except Exception:
        if copied_keys:
            remove_storage_objects(copied_keys)
        raise


def _lock_both_agendas(conn: Conn, agenda_id: int, target_agenda_id: int, user: dict) -> Row:
    """Lock the two agendas, check that both can change, and return the target."""
    conn.execute(
        "SELECT id FROM agendas WHERE id IN (%s, %s) ORDER BY id FOR UPDATE",
        (agenda_id, target_agenda_id),
    ).fetchall()
    target = conn.execute(
        "SELECT title FROM agendas WHERE id = %s", (target_agenda_id,)
    ).fetchone()
    if not target:
        raise HTTPException(status_code=404, detail="Target agenda not found")
    require_agenda_not_finalized(conn, target_agenda_id, "Target agenda not found")
    require_minutes_editable(conn, target_agenda_id, user)
    require_agenda_not_finalized(conn, agenda_id)
    require_minutes_editable(conn, agenda_id, user)
    return target


def _relocate_items(conn: Conn, rows: list[Row], target_agenda_id: int) -> list[str]:
    """Put the items at the end of the target agenda. Returns the outcomes that had to be cleared."""
    cleared = []
    for r in rows:
        iid, ititle = r["id"], r["title"]
        outcome = clear_item_minutes(conn, iid)
        if outcome:
            cleared.append(f'"{ititle}": {outcome}')
        conn.execute(
            "UPDATE agenda_items SET agenda_id = %s, position = %s WHERE id = %s",
            (target_agenda_id, next_item_position(conn, target_agenda_id, "", ititle), iid),
        )
    return cleared


@router.post("/{agenda_id}/sections/move", response_model=AgendaDetailOut, response_model_exclude_unset=True)
def move_section(
    agenda_id: int,
    body: MoveSectionIn,
    user: dict = Depends(get_staff_user),
):
    section_name = body.section.strip()
    if body.target_agenda_id == agenda_id:
        raise HTTPException(status_code=400, detail="Section is already on this agenda")
    if body.make_copy:
        return _copy_section(agenda_id, body.target_agenda_id, section_name, user)

    with pool.connection() as conn, conn.transaction():
        target = _lock_both_agendas(conn, agenda_id, body.target_agenda_id, user)
        rows = conn.execute(
            "SELECT id, title FROM agenda_items WHERE agenda_id = %s AND section = %s ORDER BY position, id FOR UPDATE",
            (agenda_id, section_name),
        ).fetchall()
        if not rows:
            raise HTTPException(status_code=404, detail="Section not found on this agenda")
        cleared = _relocate_items(conn, rows, body.target_agenda_id)
        require_ready_if_scheduled(conn, body.target_agenda_id, user, [r["id"] for r in rows])
        renumber_items(conn, agenda_id)
        touch_agenda(conn, agenda_id)
        touch_agenda(conn, body.target_agenda_id)
        log_agenda_event(
            conn,
            agenda_id,
            f'moved section "{section_name}" ({counted(len(rows), 'item')}) to {target["title"]}',
            user["username"],
            " | ".join(cleared),
        )
        log_agenda_event(
            conn,
            body.target_agenda_id,
            f'received section "{section_name}" ({counted(len(rows), 'item')})',
            user["username"],
        )
        return load_agenda(conn, agenda_id)
