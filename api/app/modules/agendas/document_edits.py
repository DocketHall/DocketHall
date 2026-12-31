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

"""Changing an agenda item's attachment: its name, description, text, position, or the item it is on."""
from contextlib import ExitStack
from dataclasses import dataclass
import hashlib
import io
import uuid

from fastapi import APIRouter, Depends, HTTPException

from ...registry.file_use import remove_unused_files
from ...auth.config import require_not_demo_mode
from ...db import pool
from ...db.rows import Conn, Row, returned_row
from ...storage import document_bucket, document_storage, staged_object
from ...tenancy import tenant_object_key
from ...saving.two_editors import NOT_NAMED
from ...saving.writes import update_row
from .finality import require_agenda_not_finalized
from .helpers import get_staff_user, load_agenda, renumber_docs, touch_agenda
from .models import DocPatch
from .schema import _SAFE_NAME_RE
from .scheduled import require_ready_if_scheduled
from .staff_answers import AgendaDetailOut


router = APIRouter()


@dataclass(frozen=True)
class _NewText:
    """Replacement contents of a text attachment, already in storage."""

    key: str
    data: bytes
    sha256: str


def _require_text_file(filename: str | None) -> None:
    if not (filename or "").lower().endswith((".txt", ".md", ".csv")):
        raise HTTPException(status_code=400, detail="Only text attachments can be edited inline")


def _stage_new_text(stack: ExitStack, agenda_id: int, item_id: int, doc_id: int, content: str) -> _NewText:
    """Store the new text before the database changes. Leaving ``stack`` on an error removes it again."""
    with pool.connection() as conn:
        require_agenda_not_finalized(conn, agenda_id)
        cur = conn.execute(
            "SELECT d.id, d.filename, d.object_key, d.content_type FROM agenda_documents d "
            "JOIN agenda_items i ON i.id = d.agenda_item_id "
            "WHERE d.id = %s AND i.id = %s AND i.agenda_id = %s",
            (doc_id, item_id, agenda_id),
        ).fetchone()
        if not cur:
            raise HTTPException(status_code=404, detail="Document not found")
        fname = cur["filename"] or ""
        _require_text_file(fname)
        ctype = cur["content_type"] or "text/plain; charset=utf-8"

    new_data = content.encode("utf-8")
    safe_name = _SAFE_NAME_RE.sub("_", fname or "document.txt").strip("._") or "document.txt"
    new_key = tenant_object_key(f"agendas/{agenda_id}/{item_id}/{uuid.uuid4().hex[:12]}_{safe_name}")
    stack.enter_context(
        staged_object(
            document_storage(),
            document_bucket(),
            new_key,
            io.BytesIO(new_data),
            length=len(new_data),
            content_type=ctype,
        )
    )
    return _NewText(new_key, new_data, hashlib.sha256(new_data).hexdigest())


def _lock_document(conn: Conn, agenda_id: int, item_id: int, doc_id: int) -> Row:
    conn.execute(
        "SELECT 1 FROM agenda_items WHERE id = %s AND agenda_id = %s FOR UPDATE",
        (item_id, agenda_id),
    ).fetchone()
    cur = conn.execute(
        "SELECT d.id, d.position, d.filename, d.object_key, d.content_type FROM agenda_documents d "
        "JOIN agenda_items i ON i.id = d.agenda_item_id "
        "WHERE d.id = %s AND i.id = %s AND i.agenda_id = %s FOR UPDATE OF d",
        (doc_id, item_id, agenda_id),
    ).fetchone()
    if not cur:
        raise HTTPException(status_code=404, detail="Document not found")
    return cur


def _destination_item(conn: Conn, agenda_id: int, item_id: int, target_item_id: int | None) -> int:
    if target_item_id is None or target_item_id == item_id:
        return item_id
    if not conn.execute(
        "SELECT 1 FROM agenda_items WHERE id = %s AND agenda_id = %s FOR UPDATE",
        (target_item_id, agenda_id),
    ).fetchone():
        raise HTTPException(status_code=404, detail="Target agenda item not found")
    return target_item_id


def _save_description(conn: Conn, doc_id: int, body: DocPatch) -> None:
    """The title and alternative text, when sent."""
    given = {name: text.strip() for name, text in (("title", body.title), ("alt_text", body.alt_text)) if text is not None}
    update_row(conn, "agenda_documents", given, {"id": doc_id}, logged=NOT_NAMED)


def _move_to_item(conn: Conn, doc_id: int, item_id: int, dest_item_id: int) -> None:
    next_pos = returned_row(conn.execute(
        "SELECT COALESCE(MAX(position), 0) + 1 FROM agenda_documents WHERE agenda_item_id = %s",
        (dest_item_id,),
    ))[0]
    conn.execute(
        "UPDATE agenda_documents SET agenda_item_id = %s, position = %s WHERE id = %s",
        (dest_item_id, next_pos, doc_id),
    )
    renumber_docs(conn, item_id)


def _place_document(conn: Conn, item_id: int, doc_id: int, position: int) -> None:
    """Give the document that place among its item's attachments, counting from 1."""
    ordered_ids = [
        r["id"]
        for r in conn.execute(
            "SELECT id FROM agenda_documents WHERE agenda_item_id = %s ORDER BY position, id",
            (item_id,),
        ).fetchall()
    ]
    if doc_id not in ordered_ids:
        return
    ordered_ids.remove(doc_id)
    target_idx = max(0, min(position - 1, len(ordered_ids)))
    ordered_ids.insert(target_idx, doc_id)
    for idx, did in enumerate(ordered_ids, start=1):
        conn.execute(
            "UPDATE agenda_documents SET position = %s WHERE id = %s",
            (idx, did),
        )


@router.patch(
    "/{agenda_id}/items/{item_id}/documents/{doc_id}",
    response_model=AgendaDetailOut, response_model_exclude_unset=True,
)
def update_document(
    agenda_id: int,
    item_id: int,
    doc_id: int,
    body: DocPatch,
    user: dict = Depends(get_staff_user),
):
    require_not_demo_mode("Updating agenda documents")
    new_text: _NewText | None = None
    old_key: str | None = None

    with ExitStack() as stack:
        if body.content is not None:
            new_text = _stage_new_text(stack, agenda_id, item_id, doc_id, body.content)

        with pool.connection() as conn, conn.transaction():
            require_agenda_not_finalized(conn, agenda_id)
            cur = _lock_document(conn, agenda_id, item_id, doc_id)
            old_key = cur["object_key"]
            dest_item_id = _destination_item(conn, agenda_id, item_id, body.target_item_id)
            _save_description(conn, doc_id, body)

            if new_text is not None:
                _require_text_file(cur["filename"])
                conn.execute(
                    "UPDATE agenda_documents SET object_key = %s, size_bytes = %s, sha256 = %s WHERE id = %s",
                    (new_text.key, len(new_text.data), new_text.sha256, doc_id),
                )

            if dest_item_id != item_id:
                _move_to_item(conn, doc_id, item_id, dest_item_id)

            if body.position is not None:
                _place_document(conn, dest_item_id, doc_id, body.position)
            elif dest_item_id != item_id:
                renumber_docs(conn, dest_item_id)

            if body.alt_text is not None:
                require_ready_if_scheduled(conn, agenda_id, user, [dest_item_id])
            touch_agenda(conn, agenda_id)
            agenda = load_agenda(conn, agenda_id)

    if new_text and old_key and old_key != new_text.key:
        remove_unused_files([old_key])
    return agenda
