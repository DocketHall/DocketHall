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

from fastapi import APIRouter, Depends

from ...refusals import NotFound, Refusal
from ...registry.file_use import remove_unused_files
from ...saving.ask_first import ask_to_delete
from ...auth.config import require_not_demo_mode
from ...audit import record_audit
from ...db import pool
from ...db.rows import Conn, Row
from ...tenancy import tenant_object_key
from ...storage import document_bucket, document_storage, remove_storage_objects
from . import item_document_queries, item_queries, queries
from .finality import require_agenda_not_finalized, require_minutes_editable
from .own_boards import get_agenda_manager, require_agenda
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
def add_item(agenda_id: int, body: ItemIn, user: dict = Depends(get_agenda_manager)):
    with pool.connection() as conn:
        add_item_to_agenda(conn, agenda_id, body, user)
        return load_agenda(conn, agenda_id)



@router.post("/{agenda_id}/items/reorder", response_model=AgendaDetailOut, response_model_exclude_unset=True)
def reorder_items(
    agenda_id: int, body: ReorderItemsIn, user: dict = Depends(get_agenda_manager)
):
    with pool.connection() as conn, conn.transaction():
        require_agenda_not_finalized(conn, agenda_id)
        require_minutes_editable(conn, agenda_id, user)
        existing = item_queries.item_ids(conn, agenda_id)
        if not existing:
            raise NotFound("Agenda not found or has no items")
        if set(body.item_ids) != set(existing) or len(body.item_ids) != len(existing):
            raise Refusal("item_ids must match all items on this agenda")
        for idx, iid in enumerate(body.item_ids, start=1):
            item_queries.set_position(conn, iid, idx)
        touch_agenda(conn, agenda_id)
        return load_agenda(conn, agenda_id)



def fetch_copy_sources(conn: Conn, item_ids: list[int]) -> list[tuple[Row, list[Row]]]:
    """Read source items and their attached document metadata for out-of-connection S3 copying."""
    sources: list[tuple[Row, list[Row]]] = []
    for src_item_id in item_ids:
        src = item_queries.item_to_copy(conn, src_item_id)
        if not src:
            raise NotFound("Agenda item not found")
        sources.append((src, item_document_queries.documents_to_copy(conn, src_item_id)))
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
        item_document_queries.insert_document(conn, {
            "agenda_item_id": new_item_id,
            **{
                name: d[name]
                for name in (
                    "position", "title", "filename", "content_type", "size_bytes", "sha256", "object_key", "uploaded_by",
                    "alt_text", "accessibility_ok",
                )
            },
        })
    return new_item_id


@router.delete("/{agenda_id}/items/{item_id}", response_model=AgendaDetailOut, response_model_exclude_unset=True)
def delete_item(agenda_id: int, item_id: int, user: dict = Depends(get_agenda_manager)):
    require_not_demo_mode("Deleting agenda items")
    with pool.connection() as conn, conn.transaction():
        require_agenda_not_finalized(conn, agenda_id)
        require_minutes_editable(conn, agenda_id, user)
        removed = remove_item(conn, agenda_id, item_id)
        if not removed:
            raise NotFound("Agenda item not found")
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


def _copy_item(agenda_id: int, item_id: int, target_agenda_id: int, user: dict) -> dict | None:
    with pool.connection() as conn:
        item = item_queries.title_on_agenda(conn, agenda_id, item_id)
        if not item:
            raise NotFound("Agenda item not found")
        target = item_queries.agenda_title(conn, target_agenda_id)
        if not target:
            raise NotFound("Target agenda not found")
        require_agenda_not_finalized(conn, target_agenda_id, "Target agenda not found")
        require_minutes_editable(conn, target_agenda_id, user)
        sources = fetch_copy_sources(conn, [item_id])

    prepared, copied_keys = copy_sources_in_storage(sources, target_agenda_id)
    try:
        with pool.connection() as conn, conn.transaction():
            require_agenda_not_finalized(conn, target_agenda_id, "Target agenda not found")
            require_minutes_editable(conn, target_agenda_id, user)
            src, new_docs = prepared[0]
            next_pos = next_item_position(conn, target_agenda_id, "", src["title"])
            copied_id = insert_copied_item(conn, src, new_docs, target_agenda_id, next_pos)
            require_ready_if_scheduled(conn, target_agenda_id, user, [copied_id])
            touch_agenda(conn, target_agenda_id)
            log_agenda_event(conn, agenda_id, f'copied item "{item["title"]}" to {target["title"]}', user["username"])
            log_agenda_event(conn, target_agenda_id, f'received copy of item "{item["title"]}"', user["username"])
            return load_agenda(conn, agenda_id)
    except Exception:
        if copied_keys:
            remove_storage_objects(copied_keys)
        raise


@router.post("/{agenda_id}/items/{item_id}/move", response_model=AgendaDetailOut, response_model_exclude_unset=True)
def move_item(
    agenda_id: int,
    item_id: int,
    body: MoveItemIn,
    user: dict = Depends(get_agenda_manager),
):
    require_agenda(user, body.target_agenda_id)
    if body.target_agenda_id == agenda_id:
        raise Refusal("Item is already on this agenda")
    if body.make_copy:
        return _copy_item(agenda_id, item_id, body.target_agenda_id, user)

    with pool.connection() as conn, conn.transaction():
        item_queries.lock_two_agendas(conn, agenda_id, body.target_agenda_id)
        item = item_queries.lock_item_title(conn, agenda_id, item_id)
        if not item:
            raise NotFound("Agenda item not found")
        target = item_queries.agenda_title(conn, body.target_agenda_id)
        if not target:
            raise NotFound("Target agenda not found")
        require_agenda_not_finalized(conn, body.target_agenda_id, "Target agenda not found")
        require_minutes_editable(conn, body.target_agenda_id, user)
        require_agenda_not_finalized(conn, agenda_id)
        require_minutes_editable(conn, agenda_id, user)
        next_pos = next_item_position(conn, body.target_agenda_id, "", item["title"])
        cleared = clear_item_minutes(conn, item_id)
        item_queries.move_to_agenda(conn, item_id, body.target_agenda_id, next_pos)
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
        ag = item_queries.agenda_body(conn, agenda_id)
        if not ag:
            raise NotFound("Agenda not found")
        require_agenda_not_finalized(conn, agenda_id)
        require_minutes_editable(conn, agenda_id, user)
        it = item_queries.title_on_agenda(conn, agenda_id, item_id)
        if not it:
            raise NotFound("Agenda item not found")
        next_pos = queries.next_backlog_position(conn)
        target_body = (body.target_body.strip() if body and body.target_body is not None else ag["body"])
        target_date = body.target_date if body else None
        cleared = clear_item_minutes(conn, item_id)
        item_queries.move_to_backlog(conn, item_id, position=next_pos, target_body=target_body, target_date=target_date)
        renumber_items(conn, agenda_id)
        touch_agenda(conn, agenda_id)
        log_agenda_event(conn, agenda_id, f'moved item "{it["title"]}" to backlog', user["username"], cleared)
        return load_agenda(conn, agenda_id)


def _copy_section(agenda_id: int, target_agenda_id: int, section_name: str, user: dict) -> dict | None:
    with pool.connection() as conn:
        target = item_queries.agenda_title(conn, target_agenda_id)
        if not target:
            raise NotFound("Target agenda not found")
        require_agenda_not_finalized(conn, target_agenda_id, "Target agenda not found")
        require_minutes_editable(conn, target_agenda_id, user)
        copied = item_queries.section_item_ids(conn, agenda_id, section_name)
        if not copied:
            raise NotFound("Section not found on this agenda")
        sources = fetch_copy_sources(conn, copied)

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
                f'copied section "{section_name}" ({counted(len(copied), 'item')}) to {target["title"]}',
                user["username"],
            )
            log_agenda_event(
                conn,
                target_agenda_id,
                f'received copy of section "{section_name}" ({counted(len(copied), 'item')})',
                user["username"],
            )
            return load_agenda(conn, agenda_id)
    except Exception:
        if copied_keys:
            remove_storage_objects(copied_keys)
        raise


def _lock_both_agendas(conn: Conn, agenda_id: int, target_agenda_id: int, user: dict) -> Row:
    """Lock the two agendas, check that both can change, and return the target."""
    item_queries.lock_two_agendas(conn, agenda_id, target_agenda_id)
    target = item_queries.agenda_title(conn, target_agenda_id)
    if not target:
        raise NotFound("Target agenda not found")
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
        item_queries.move_to_agenda(conn, iid, target_agenda_id, next_item_position(conn, target_agenda_id, "", ititle))
    return cleared


@router.post("/{agenda_id}/sections/move", response_model=AgendaDetailOut, response_model_exclude_unset=True)
def move_section(
    agenda_id: int,
    body: MoveSectionIn,
    user: dict = Depends(get_agenda_manager),
):
    require_agenda(user, body.target_agenda_id)
    section_name = body.section.strip()
    if body.target_agenda_id == agenda_id:
        raise Refusal("Section is already on this agenda")
    if body.make_copy:
        return _copy_section(agenda_id, body.target_agenda_id, section_name, user)

    with pool.connection() as conn, conn.transaction():
        target = _lock_both_agendas(conn, agenda_id, body.target_agenda_id, user)
        rows = item_queries.lock_section_items(conn, agenda_id, section_name)
        if not rows:
            raise NotFound("Section not found on this agenda")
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
