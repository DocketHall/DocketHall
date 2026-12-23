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
"""Agenda backlog CRUD, attachments, and assignment routes."""
import hashlib
import io
import os
import uuid
from datetime import date

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from psycopg import sql

from ..dates import add_months
from ..auth.config import require_not_demo_mode
from ..audit import record_audit
from ..civic_time import city_today
from ..db import pool
from ..rows import Row
from ..storage import safe_inline_media_type, staged_object
from ..tenancy import tenant_object_key
from .items import copy_sources_in_storage, fetch_copy_sources, insert_copied_item
from .helpers import (
    advance_due_date,
    clear_item_minutes,
    doc_type_label,
    log_agenda_event,
    next_item_position,
    renumber_docs,
    require_agenda_not_finalized,
    require_minutes_editable,
    touch_agenda,
    validate_doc,
    get_staff_user,
)
from .models import (
    BacklogItemIn,
    BacklogItemPatch,
    MoveItemIn,
)
from .schema import (
    MAX_DOC_BYTES,
    _SAFE_NAME_RE,
    document_bucket,
    read_upload_limited,
    remove_storage_objects,
    document_storage,
)

router = APIRouter()

def _load_backlog(conn) -> list[dict]:
    item_rows = conn.execute(
        "SELECT i.id, i.position, i.title, i.description, i.section, i.presenter, "
        "       i.recommended_motion, i.fiscal_impact, i.revision_status, "
        "       i.target_body, i.target_date, i.todo_status, i.assigned_to, "
        "       i.recurrence, i.recurrence_month, i.source_agenda_id, a.title AS source_agenda_title, "
        "       i.source_item_id, i.completed_at, i.created_at, i.folder "
        "FROM agenda_items i "
        "LEFT JOIN agendas a ON a.id = i.source_agenda_id "
        "WHERE i.agenda_id IS NULL "
        "ORDER BY CASE WHEN i.todo_status = 'done' THEN 1 ELSE 0 END, "
        "         i.target_date ASC NULLS LAST, i.position, i.id"
    ).fetchall()
    item_ids = [r["id"] for r in item_rows]
    docs_by_item: dict[int, list[dict]] = {iid: [] for iid in item_ids}
    if item_ids:
        doc_rows = conn.execute(
            "SELECT id, agenda_item_id, position, title, filename, content_type, size_bytes, sha256, object_key, created_at "
            "FROM agenda_documents WHERE agenda_item_id = ANY(%s) ORDER BY position, id",
            (item_ids,),
        ).fetchall()
        for dr in doc_rows:
            docs_by_item[dr["agenda_item_id"]].append({
                "id": dr["id"],
                "position": dr["position"],
                "title": dr["title"],
                "filename": dr["filename"],
                "content_type": dr["content_type"],
                "doc_type": doc_type_label(dr["filename"]),
                "size_bytes": dr["size_bytes"],
                "sha256": dr["sha256"],
                "object_key": dr["object_key"],
                "created_at": dr["created_at"].isoformat() if dr["created_at"] else None,
            })
    return [
        {
            "id": it["id"],
            "position": it["position"],
            "title": it["title"],
            "description": it["description"],
            "section": it["section"],
            "presenter": it["presenter"],
            "recommended_motion": it["recommended_motion"],
            "fiscal_impact": it["fiscal_impact"],
            "revision_status": it["revision_status"],
            "target_body": it["target_body"],
            "target_date": it["target_date"].isoformat() if it["target_date"] else None,
            "todo_status": it["todo_status"],
            "assigned_to": it["assigned_to"],
            "recurrence": it["recurrence"],
            "recurrence_month": it["recurrence_month"],
            "source_agenda_id": it["source_agenda_id"],
            "source_agenda_title": it["source_agenda_title"] or "",
            "source_item_id": it["source_item_id"],
            "completed_at": it["completed_at"].isoformat() if it["completed_at"] else None,
            "created_at": it["created_at"].isoformat() if it["created_at"] else None,
            "folder": it["folder"] or "",
            "documents": docs_by_item[it["id"]],
        }
        for it in item_rows
    ]


@router.get("/backlog")
def list_backlog(_: dict = Depends(get_staff_user)):
    with pool.connection() as conn:
        return _load_backlog(conn)


@router.get("/backlog/for-agenda/{agenda_id}")
def backlog_for_agenda(agenda_id: int, _: dict = Depends(get_staff_user)):  # noqa: C901
    with pool.connection() as conn:
        ag = conn.execute(
            "SELECT id, body, meeting_date FROM agendas WHERE id = %s",
            (agenda_id,),
        ).fetchone()
        if not ag:
            raise HTTPException(status_code=404, detail="Agenda not found")
        ag_body = ag["body"] or ""
        ag_date: date = ag["meeting_date"] or city_today(conn)
        linked_ids = {
            r["backlog_item_id"]
            for r in conn.execute(
                "SELECT backlog_item_id FROM backlog_agenda_links WHERE agenda_id = %s",
                (agenda_id,),
            ).fetchall()
        }
        is_first_in_month = False
        if ag["meeting_date"]:
            month_start = date(ag_date.year, ag_date.month, 1)
            month_end = add_months(month_start, 1)
            earlier = conn.execute(
                "SELECT 1 FROM agendas "
                "WHERE body = %s AND meeting_date >= %s AND meeting_date < %s "
                "  AND (meeting_date < %s OR (meeting_date = %s AND id < %s)) "
                "LIMIT 1",
                (ag_body, month_start, month_end, ag_date, ag_date, agenda_id),
            ).fetchone()
            is_first_in_month = earlier is None

        matching: list[dict] = []
        for it in _load_backlog(conn):
            if it["todo_status"] == "done":
                continue
            if it["id"] in linked_ids:
                continue
            if it["target_body"] and ag_body and it["target_body"] != ag_body:
                continue
            if it["target_body"] and not ag_body:
                continue

            rec = it["recurrence"]
            if rec == "every_agenda":
                matching.append(it)
            elif rec == "first_agenda_month":
                rm = it["recurrence_month"]
                if rm and ag["meeting_date"] and ag_date.month == rm and is_first_in_month:
                    matching.append(it)
            elif it["target_date"] and date.fromisoformat(it["target_date"]) <= ag_date:
                matching.append(it)
        return matching


@router.post("/backlog", status_code=201)
def create_backlog_item(body: BacklogItemIn, _: dict = Depends(get_staff_user)):
    title = body.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Item title is required")
    rec_month = body.recurrence_month
    if body.recurrence == "first_agenda_month":
        if not rec_month or not (1 <= rec_month <= 12):
            raise HTTPException(
                status_code=400,
                detail="Month (1-12) is required for first-agenda-of-month recurrence",
            )
    else:
        rec_month = None
    with pool.connection() as conn:
        # Locked, so that neither can be deleted before the new item is saved.
        for table, source_id, name in (
            ("agendas", body.source_agenda_id, "agenda"), ("agenda_items", body.source_item_id, "agenda item"),
        ):
            query = sql.SQL("SELECT 1 FROM {} WHERE id = %s FOR KEY SHARE").format(sql.Identifier(table))
            if source_id is not None and not conn.execute(query, (source_id,)).fetchone():
                raise HTTPException(status_code=404, detail=f"The {name} this item comes from was not found")
        next_pos = conn.execute(
            "SELECT COALESCE(MAX(position), 0) + 1 FROM agenda_items WHERE agenda_id IS NULL"
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO agenda_items "
            "(agenda_id, position, title, description, section, presenter, recommended_motion, "
            " fiscal_impact, revision_status, target_body, target_date, todo_status, assigned_to, "
            " recurrence, recurrence_month, source_agenda_id, source_item_id, folder) "
            "VALUES (NULL, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (
                next_pos,
                title,
                body.description.strip(),
                body.section.strip(),
                body.presenter.strip(),
                body.recommended_motion.strip(),
                body.fiscal_impact.strip(),
                body.revision_status,
                body.target_body.strip(),
                body.target_date,
                body.todo_status,
                body.assigned_to.strip(),
                body.recurrence,
                rec_month,
                body.source_agenda_id,
                body.source_item_id,
                body.folder.strip(),
            ),
        )
        return _load_backlog(conn)


@router.patch("/backlog/{item_id}")
def update_backlog_item(item_id: int, body: BacklogItemPatch, _: dict = Depends(get_staff_user)):
    if body.title is not None and not body.title.strip():
        raise HTTPException(status_code=400, detail="Item title cannot be empty")
    with pool.connection() as conn:
        cur = conn.execute(
            "SELECT target_date, recurrence, recurrence_month, todo_status "
            "FROM agenda_items WHERE id = %s AND agenda_id IS NULL",
            (item_id,),
        ).fetchone()
        if not cur:
            raise HTTPException(status_code=404, detail="Backlog item not found")
        cur_due, cur_rec = cur["target_date"], cur["recurrence"]
        cur_month, cur_status = cur["recurrence_month"], cur["todo_status"]
        next_rec = body.recurrence if body.recurrence is not None else cur_rec
        next_month = body.recurrence_month if body.recurrence_month is not None else cur_month
        if next_rec != "first_agenda_month":
            next_month = None
        elif not next_month or not (1 <= next_month <= 12):
            raise HTTPException(
                status_code=400,
                detail="Month (1-12) is required for first-agenda-of-month recurrence",
            )
        next_status = body.todo_status if body.todo_status is not None else cur_status
        next_due = None if body.clear_target_date else (body.target_date if body.target_date is not None else cur_due)
        completed_at_set = False
        completed_at_clear = False
        if (
            body.todo_status == "done"
            and body.advance_recurring
            and next_rec in ("monthly", "quarterly", "yearly", "first_agenda_month")
        ):
            next_due = advance_due_date(next_due, next_rec, next_month, city_today(conn))
            next_status = "open"
            completed_at_clear = True
        elif body.todo_status == "done" and cur_status != "done":
            completed_at_set = True
        elif body.todo_status is not None and body.todo_status != "done" and cur_status == "done":
            completed_at_clear = True

        conn.execute(
            "UPDATE agenda_items SET "
            "title = COALESCE(%s, title), "
            "description = COALESCE(%s, description), "
            "section = COALESCE(%s, section), "
            "presenter = COALESCE(%s, presenter), "
            "recommended_motion = COALESCE(%s, recommended_motion), "
            "fiscal_impact = COALESCE(%s, fiscal_impact), "
            "revision_status = COALESCE(%s, revision_status), "
            "target_body = COALESCE(%s, target_body), "
            "target_date = %s, "
            "assigned_to = COALESCE(%s, assigned_to), "
            "recurrence = %s, "
            "recurrence_month = %s, "
            "todo_status = %s, "
            "folder = COALESCE(%s, folder), "
            "completed_at = CASE WHEN %s THEN now() WHEN %s THEN NULL ELSE completed_at END "
            "WHERE id = %s AND agenda_id IS NULL",
            (
                body.title.strip() if body.title is not None else None,
                body.description.strip() if body.description is not None else None,
                body.section.strip() if body.section is not None else None,
                body.presenter.strip() if body.presenter is not None else None,
                body.recommended_motion.strip() if body.recommended_motion is not None else None,
                body.fiscal_impact.strip() if body.fiscal_impact is not None else None,
                body.revision_status,
                body.target_body.strip() if body.target_body is not None else None,
                next_due,
                body.assigned_to.strip() if body.assigned_to is not None else None,
                next_rec,
                next_month,
                next_status,
                body.folder.strip() if body.folder is not None else None,
                completed_at_set,
                completed_at_clear,
                item_id,
            ),
        )
        return _load_backlog(conn)


@router.delete("/backlog/{item_id}")
def delete_backlog_item(item_id: int, user: dict = Depends(get_staff_user)):
    require_not_demo_mode("Deleting backlog items")
    with pool.connection() as conn:
        keys = [
            r["object_key"]
            for r in conn.execute(
                "SELECT object_key FROM agenda_documents WHERE agenda_item_id = %s",
                (item_id,),
            ).fetchall()
        ]
        row = conn.execute(
            "DELETE FROM agenda_items WHERE id = %s AND agenda_id IS NULL RETURNING id, title",
            (item_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Backlog item not found")
        record_audit(
            user["username"],
            "agenda.backlog_item_deleted",
            "agenda_items",
            item_id,
            f"Deleted backlog item '{row['title']}'",
            conn=conn,
        )
        items = _load_backlog(conn)
    remove_storage_objects(keys)
    return items


@router.post("/backlog/{item_id}/documents", status_code=201)
async def upload_backlog_document(
    item_id: int,
    file: UploadFile = File(...),
    title: str = Form("", max_length=300),
    override_reason: str = Form("", max_length=500),
    user: dict = Depends(get_staff_user),
):
    require_not_demo_mode("Uploading backlog documents")
    data = await read_upload_limited(file, MAX_DOC_BYTES, "100 MB")
    if not data:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")
    safe_name, content_type = validate_doc(file.filename or "", data)
    doc_title = title.strip() or safe_name
    digest = hashlib.sha256(data).hexdigest()

    def _store() -> list[dict]:
        with pool.connection() as conn:
            if not conn.execute(
                "SELECT 1 FROM agenda_items WHERE id = %s AND agenda_id IS NULL",
                (item_id,),
            ).fetchone():
                raise HTTPException(status_code=404, detail="Backlog item not found")
            if content_type == "application/pdf":
                # Imported here: at the top it loops through a package __init__.
                from ..pdf.companions import enforce_pdf_upload_policy
                enforce_pdf_upload_policy(
                    conn, user, "agenda_document", item_id, data,
                    filename=safe_name, override_reason=override_reason,
                )

        object_key = tenant_object_key(f"backlog/{item_id}/{uuid.uuid4().hex[:12]}_{safe_name}")
        with staged_object(  # noqa: SIM117
            document_storage(),
            document_bucket(),
            object_key,
            io.BytesIO(data),
            length=len(data),
            content_type=content_type,
        ):
            with pool.connection() as conn, conn.transaction():
                if not conn.execute(
                    "SELECT 1 FROM agenda_items WHERE id = %s AND agenda_id IS NULL FOR UPDATE",
                    (item_id,),
                ).fetchone():
                    raise HTTPException(status_code=404, detail="Backlog item not found")
                next_pos = conn.execute(
                    "SELECT COALESCE(MAX(position), 0) + 1 FROM agenda_documents WHERE agenda_item_id = %s",
                    (item_id,),
                ).fetchone()[0]
                conn.execute(
                    "INSERT INTO agenda_documents "
                    "(agenda_item_id, position, title, filename, content_type, size_bytes, sha256, object_key, uploaded_by) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                    (item_id, next_pos, doc_title, safe_name, content_type, len(data), digest, object_key, user["id"]),
                )
                return _load_backlog(conn)

    return await run_in_threadpool(_store)


@router.delete("/backlog/{item_id}/documents/{doc_id}")
def delete_backlog_document(item_id: int, doc_id: int, user: dict = Depends(get_staff_user)):
    require_not_demo_mode("Deleting backlog documents")
    with pool.connection() as conn:
        row = conn.execute(
            "DELETE FROM agenda_documents d USING agenda_items i "
            "WHERE d.id = %s AND d.agenda_item_id = i.id AND i.id = %s AND i.agenda_id IS NULL "
            "RETURNING d.object_key, d.title, d.filename",
            (doc_id, item_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Document not found")
        renumber_docs(conn, item_id)
        record_audit(
            user["username"],
            "agenda.backlog_document_deleted",
            "agenda_documents",
            doc_id,
            f"Deleted backlog document '{row['title'] or row['filename']}' from item #{item_id}",
            conn=conn,
        )
        items = _load_backlog(conn)
        still_referenced = bool(
            row["object_key"] and conn.execute("SELECT 1 FROM agenda_documents WHERE object_key = %s LIMIT 1", (row["object_key"],)).fetchone()
        )
    if not still_referenced:
        remove_storage_objects([row["object_key"]])
    return items


@router.get("/backlog/documents/{doc_id}/download")
def download_backlog_document(doc_id: int, _: dict = Depends(get_staff_user)):
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT d.filename, d.content_type, d.object_key "
            "FROM agenda_documents d "
            "JOIN agenda_items i ON i.id = d.agenda_item_id "
            "WHERE d.id = %s AND i.agenda_id IS NULL",
            (doc_id,),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Document not found")
    filename, content_type, object_key = row["filename"], row["content_type"], row["object_key"]
    try:
        obj = document_storage().get_object(document_bucket(), object_key)
    except Exception as exc:
        raise HTTPException(status_code=404, detail="Document file not found") from exc

    head = obj.read(4096)
    effective_ctype = (
        "text/plain"
        if (content_type or "").lower().startswith("text/markdown")
        else (content_type or "application/octet-stream")
    )
    media_type, disp = safe_inline_media_type(head, effective_ctype)

    def stream():
        try:
            if head:
                yield head
            yield from obj.stream(65536)
        finally:
            obj.close()
            obj.release_conn()

    safe_fn = _SAFE_NAME_RE.sub("_", os.path.basename(filename or "document")).strip("._") or "document"
    return StreamingResponse(
        stream(),
        media_type=media_type,
        headers={
            "Content-Disposition": f'{disp}; filename="{safe_fn}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


def _place_backlog_item(
    conn,
    item_id: int,
    target_agenda_id: int,
    user: dict,
    *,
    copy: bool,
    section: str,
    prepared: list[tuple[Row, list[dict]]] | None,
) -> int:
    """Move or copy a backlog item onto an agenda. `prepared` holds the storage copies a copy needs."""
    item = conn.execute(
        "SELECT title, recurrence, target_date, recurrence_month "
        "FROM agenda_items WHERE id = %s AND agenda_id IS NULL",
        (item_id,),
    ).fetchone()
    if not item:
        raise HTTPException(status_code=404, detail="Backlog item not found")
    title, recurrence = item["title"], item["recurrence"]
    due, recurrence_month = item["target_date"], item["recurrence_month"]
    require_agenda_not_finalized(conn, target_agenda_id, "Target agenda not found")
    require_minutes_editable(conn, target_agenda_id, user)
    locked = conn.execute(
        "SELECT recurrence FROM agenda_items WHERE id = %s AND agenda_id IS NULL FOR UPDATE",
        (item_id,),
    ).fetchone()
    if not locked:
        raise HTTPException(status_code=404, detail="Backlog item not found")
    if (copy or locked["recurrence"] != "none") and prepared is None:
        raise HTTPException(status_code=409, detail="Backlog item changed concurrently; please retry")
    own_section = conn.execute("SELECT section FROM agenda_items WHERE id = %s", (item_id,)).fetchone()["section"]
    next_pos = next_item_position(conn, target_agenda_id, section or own_section)
    if prepared is not None:
        src, new_docs = prepared[0]
        placed_id = insert_copied_item(conn, src, new_docs, target_agenda_id, next_pos)
        conn.execute(
            "INSERT INTO backlog_agenda_links (backlog_item_id, agenda_id) "
            "VALUES (%s, %s) ON CONFLICT DO NOTHING",
            (item_id, target_agenda_id),
        )
        if recurrence in ("monthly", "quarterly", "yearly", "first_agenda_month"):
            meeting_date = conn.execute(
                "SELECT meeting_date FROM agendas WHERE id = %s", (target_agenda_id,)
            ).fetchone()["meeting_date"]
            conn.execute(
                "UPDATE agenda_items SET target_date = %s WHERE id = %s",
                (advance_due_date(meeting_date or due, recurrence, recurrence_month, city_today(conn)), item_id),
            )
    else:
        placed_id = item_id
        clear_item_minutes(conn, item_id)
        conn.execute(
            "UPDATE agenda_items SET agenda_id = %s, position = %s WHERE id = %s",
            (target_agenda_id, next_pos, item_id),
        )
    if section:
        conn.execute("UPDATE agenda_items SET section = %s WHERE id = %s", (section, placed_id))
    log_agenda_event(conn, target_agenda_id, f'added "{title}" from Todos & Backlog', user["username"])
    touch_agenda(conn, target_agenda_id)
    return placed_id


def _backlog_copy_sources(conn, item_id: int, copy: bool) -> list[tuple[Row, list[Row]]] | None:
    """Return what must be copied to assign the item, or None if the item itself moves."""
    item = conn.execute(
        "SELECT recurrence FROM agenda_items WHERE id = %s AND agenda_id IS NULL",
        (item_id,),
    ).fetchone()
    if not item:
        raise HTTPException(status_code=404, detail="Backlog item not found")
    # A recurring todo stays in the backlog; the agenda receives an instance of it.
    return fetch_copy_sources(conn, [item_id]) if copy or item["recurrence"] != "none" else None


def assign_backlog_item_to_agenda(
    conn, item_id: int, agenda_id: int, user: dict, *, copy: bool = False, section: str = ""
) -> int:
    """Assign a backlog item inside the caller's transaction and return the agenda item's id.

    Recurring items keep their backlog entry (with the next due date) and add a copy, including
    attachments. Raises HTTPException if the item or agenda is missing or the agenda is finalized.
    """
    sources = _backlog_copy_sources(conn, item_id, copy)
    require_agenda_not_finalized(conn, agenda_id, "Target agenda not found")
    prepared, copied_keys = (None, []) if sources is None else copy_sources_in_storage(sources, agenda_id)
    try:
        return _place_backlog_item(
            conn, item_id, agenda_id, user, copy=copy, section=section.strip(), prepared=prepared
        )
    except Exception:
        if copied_keys:
            remove_storage_objects(copied_keys)
        raise


@router.post("/backlog/{item_id}/assign")
def assign_backlog_item(
    item_id: int,
    body: MoveItemIn,
    user: dict = Depends(get_staff_user),
):
    with pool.connection() as conn:
        sources = _backlog_copy_sources(conn, item_id, body.copy)
        require_agenda_not_finalized(conn, body.target_agenda_id, "Target agenda not found")
    # Copy attachments without holding a database connection.
    prepared, copied_keys = (
        (None, []) if sources is None else copy_sources_in_storage(sources, body.target_agenda_id)
    )
    try:
        with pool.connection() as conn, conn.transaction():
            _place_backlog_item(
                conn, item_id, body.target_agenda_id, user, copy=body.copy, section="", prepared=prepared
            )
            return _load_backlog(conn)
    except Exception:
        if copied_keys:
            remove_storage_objects(copied_keys)
        raise
