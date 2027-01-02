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

from fastapi import APIRouter, Depends

from ...refusals import NotFound, Refusal
from ...registry.file_use import remove_unused_files
from ...auth.config import require_not_demo_mode
from ...db import pool
from ...db.rows import Conn, Row
from ...storage import document_bucket, document_storage, staged_object
from ...tenancy import tenant_object_key
from . import item_document_queries, item_queries
from .finality import require_agenda_not_finalized
from .helpers import load_agenda, renumber_docs, touch_agenda
from .models import DocPatch
from .own_boards import get_agenda_manager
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
        raise Refusal("Only text attachments can be edited inline")


def _stage_new_text(stack: ExitStack, agenda_id: int, item_id: int, doc_id: int, content: str) -> _NewText:
    """Store the new text before the database changes. Leaving ``stack`` on an error removes it again."""
    with pool.connection() as conn:
        require_agenda_not_finalized(conn, agenda_id)
        cur = item_document_queries.document_of_item(conn, agenda_id, item_id, doc_id)
        if not cur:
            raise NotFound("Document not found")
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
    item_queries.lock_item(conn, agenda_id, item_id)
    cur = item_document_queries.lock_document(conn, agenda_id, item_id, doc_id)
    if not cur:
        raise NotFound("Document not found")
    return cur


def _destination_item(conn: Conn, agenda_id: int, item_id: int, target_item_id: int | None) -> int:
    if target_item_id is None or target_item_id == item_id:
        return item_id
    if not item_queries.lock_item(conn, agenda_id, target_item_id):
        raise NotFound("Target agenda item not found")
    return target_item_id


def _save_description(conn: Conn, doc_id: int, body: DocPatch) -> None:
    """The title and alternative text, when sent."""
    given = {name: text.strip() for name, text in (("title", body.title), ("alt_text", body.alt_text)) if text is not None}
    item_document_queries.update_document(conn, doc_id, given)


def _move_to_item(conn: Conn, doc_id: int, item_id: int, dest_item_id: int) -> None:
    next_pos = item_document_queries.next_document_position(conn, dest_item_id)
    item_document_queries.move_document(conn, doc_id, dest_item_id, next_pos)
    renumber_docs(conn, item_id)


def _place_document(conn: Conn, item_id: int, doc_id: int, position: int) -> None:
    """Give the document that place among its item's attachments, counting from 1."""
    ordered_ids = item_document_queries.document_ids_in_order(conn, item_id)
    if doc_id not in ordered_ids:
        return
    ordered_ids.remove(doc_id)
    target_idx = max(0, min(position - 1, len(ordered_ids)))
    ordered_ids.insert(target_idx, doc_id)
    for idx, did in enumerate(ordered_ids, start=1):
        item_document_queries.set_document_position(conn, did, idx)


@router.patch(
    "/{agenda_id}/items/{item_id}/documents/{doc_id}",
    response_model=AgendaDetailOut, response_model_exclude_unset=True,
)
def update_document(
    agenda_id: int,
    item_id: int,
    doc_id: int,
    body: DocPatch,
    user: dict = Depends(get_agenda_manager),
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
                item_document_queries.replace_document_file(
                    conn, doc_id, object_key=new_text.key, size_bytes=len(new_text.data), sha256=new_text.sha256,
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
