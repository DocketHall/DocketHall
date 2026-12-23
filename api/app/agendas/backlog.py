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
from fastapi.responses import Response, StreamingResponse
from psycopg import sql

from ..agenda_pdf import render_single_document_pdf
from ..auth import require_not_demo_mode
from ..audit import record_audit
from ..civic_time import city_today
from ..db import pool
from ..storage import staged_object
from ..tenancy import tenant_object_key
from .items import _copy_sources_in_storage, _fetch_copy_sources, _insert_copied_item
from .models import *  # noqa: F401,F403
from .schema import (
    MAX_DOC_BYTES,
    _SAFE_NAME_RE,
    _bucket,
    _read_upload_limited,
    _remove_storage_objects,
    _storage,
)
from .helpers import *  # noqa: F401,F403
from .helpers import (
    _next_item_position,
    _add_months,
    _advance_due_date,
    _clear_item_minutes,
    _doc_type_label,
    _log_agenda_event,
    _renumber_docs,
    _require_agenda_not_finalized,
    _require_minutes_editable,
    _touch_agenda,
    _validate_doc,
)

router = APIRouter()

def _load_backlog(conn) -> list[dict]:
    item_rows = conn.execute(
        "SELECT i.id, i.position, i.title, i.description, i.section, i.presenter, "
        "       i.recommended_motion, i.fiscal_impact, i.revision_status, "
        "       i.target_body, i.target_date, i.todo_status, i.assigned_to, "
        "       i.recurrence, i.recurrence_month, i.source_agenda_id, a.title, "
        "       i.source_item_id, i.completed_at, i.created_at, i.folder "
        "FROM agenda_items i "
        "LEFT JOIN agendas a ON a.id = i.source_agenda_id "
        "WHERE i.agenda_id IS NULL "
        "ORDER BY CASE WHEN i.todo_status = 'done' THEN 1 ELSE 0 END, "
        "         i.target_date ASC NULLS LAST, i.position, i.id"
    ).fetchall()
    item_ids = [r[0] for r in item_rows]
    docs_by_item: dict[int, list[dict]] = {iid: [] for iid in item_ids}
    if item_ids:
        doc_rows = conn.execute(
            "SELECT id, agenda_item_id, position, title, filename, content_type, size_bytes, sha256, object_key, created_at "
            "FROM agenda_documents WHERE agenda_item_id = ANY(%s) ORDER BY position, id",
            (item_ids,),
        ).fetchall()
        for dr in doc_rows:
            docs_by_item[dr[1]].append({
                "id": dr[0],
                "position": dr[2],
                "title": dr[3],
                "filename": dr[4],
                "content_type": dr[5],
                "doc_type": _doc_type_label(dr[4], dr[5]),
                "size_bytes": dr[6],
                "sha256": dr[7],
                "object_key": dr[8],
                "created_at": dr[9].isoformat() if dr[9] else None,
            })
    return [
        {
            "id": it[0],
            "position": it[1],
            "title": it[2],
            "description": it[3],
            "section": it[4],
            "presenter": it[5],
            "recommended_motion": it[6],
            "fiscal_impact": it[7],
            "revision_status": it[8],
            "target_body": it[9],
            "target_date": it[10].isoformat() if it[10] else None,
            "todo_status": it[11],
            "assigned_to": it[12],
            "recurrence": it[13],
            "recurrence_month": it[14],
            "source_agenda_id": it[15],
            "source_agenda_title": it[16] or "",
            "source_item_id": it[17],
            "completed_at": it[18].isoformat() if it[18] else None,
            "created_at": it[19].isoformat() if it[19] else None,
            "folder": it[20] or "",
            "documents": docs_by_item[it[0]],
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
        ag_body = ag[1] or ""
        ag_date: date = ag[2] or city_today(conn)
        linked_ids = {
            r[0]
            for r in conn.execute(
                "SELECT backlog_item_id FROM backlog_agenda_links WHERE agenda_id = %s",
                (agenda_id,),
            ).fetchall()
        }
        is_first_in_month = False
        if ag[2]:
            month_start = date(ag_date.year, ag_date.month, 1)
            month_end = _add_months(month_start, 1)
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
                if rm and ag[2] and ag_date.month == rm and is_first_in_month:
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
        cur_due, cur_rec, cur_month, cur_status = cur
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
            next_due = _advance_due_date(next_due, next_rec, next_month, city_today(conn))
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
            r[0]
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
            f"Deleted backlog item '{row[1]}'",
            conn=conn,
        )
        items = _load_backlog(conn)
    _remove_storage_objects(keys)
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
    data = await _read_upload_limited(file, MAX_DOC_BYTES, "100 MB")
    if not data:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")
    safe_name, content_type = _validate_doc(file.filename or "", data)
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
                from ..pdf_companions import enforce_pdf_upload_policy
                enforce_pdf_upload_policy(
                    conn, user, "agenda_document", item_id, data,
                    filename=safe_name, override_reason=override_reason,
                )

        object_key = tenant_object_key(f"backlog/{item_id}/{uuid.uuid4().hex[:12]}_{safe_name}")
        with staged_object(  # noqa: SIM117
            _storage(),
            _bucket(),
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
        _renumber_docs(conn, item_id)
        record_audit(
            user["username"],
            "agenda.backlog_document_deleted",
            "agenda_documents",
            doc_id,
            f"Deleted backlog document '{row[1] or row[2]}' from item #{item_id}",
            conn=conn,
        )
        items = _load_backlog(conn)
        still_referenced = bool(
            row[0] and conn.execute("SELECT 1 FROM agenda_documents WHERE object_key = %s LIMIT 1", (row[0],)).fetchone()
        )
    if not still_referenced:
        _remove_storage_objects([row[0]])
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
    filename, content_type, object_key = row
    try:
        obj = _storage().get_object(_bucket(), object_key)
    except Exception as exc:
        raise HTTPException(status_code=404, detail="Document file not found") from exc
    from ..storage import safe_inline_media_type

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


@router.get("/backlog/documents/{doc_id}/pdf")
def view_backlog_document_as_pdf(doc_id: int, _: dict = Depends(get_staff_user)):
    with pool.connection() as conn:
        backlog = _load_backlog(conn)
    target_item = None
    target_doc = None
    for it in backlog:
        for d in it["documents"]:
            if d["id"] == doc_id:
                target_item, target_doc = it, d
                break
        if target_doc:
            break
    if not target_doc:
        raise HTTPException(status_code=404, detail="Document not found")
    from ..storage import read_object_limited

    try:
        obj = _storage().get_object(_bucket(), target_doc["object_key"])
        try:
            raw = read_object_limited(obj, 50 * 1024 * 1024, detail="Document exceeds size limit")
        finally:
            obj.close()
            obj.release_conn()
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=404, detail="Document file not found") from exc
    pdf_bytes = render_single_document_pdf(target_item, target_doc, raw)
    raw_base = os.path.splitext(os.path.basename(target_doc["filename"] or "document"))[0]
    base = _SAFE_NAME_RE.sub("_", raw_base).strip("._") or "document"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{base}.pdf"',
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
    prepared: list[tuple[tuple, list[tuple]]] | None,
) -> int:
    """Move or copy a backlog item onto an agenda. `prepared` holds the storage copies a copy needs."""
    item = conn.execute(
        "SELECT title, recurrence, target_date, recurrence_month "
        "FROM agenda_items WHERE id = %s AND agenda_id IS NULL",
        (item_id,),
    ).fetchone()
    if not item:
        raise HTTPException(status_code=404, detail="Backlog item not found")
    title, recurrence, due, recurrence_month = item
    _require_agenda_not_finalized(conn, target_agenda_id, "Target agenda not found")
    _require_minutes_editable(conn, target_agenda_id, user)
    locked = conn.execute(
        "SELECT recurrence FROM agenda_items WHERE id = %s AND agenda_id IS NULL FOR UPDATE",
        (item_id,),
    ).fetchone()
    if not locked:
        raise HTTPException(status_code=404, detail="Backlog item not found")
    if (copy or locked[0] != "none") and prepared is None:
        raise HTTPException(status_code=409, detail="Backlog item changed concurrently; please retry")
    own_section = conn.execute("SELECT section FROM agenda_items WHERE id = %s", (item_id,)).fetchone()[0]
    next_pos = _next_item_position(conn, target_agenda_id, section or own_section)
    if prepared is not None:
        src, new_docs = prepared[0]
        placed_id = _insert_copied_item(conn, src, new_docs, target_agenda_id, next_pos)
        conn.execute(
            "INSERT INTO backlog_agenda_links (backlog_item_id, agenda_id) "
            "VALUES (%s, %s) ON CONFLICT DO NOTHING",
            (item_id, target_agenda_id),
        )
        if recurrence in ("monthly", "quarterly", "yearly", "first_agenda_month"):
            meeting_date = conn.execute(
                "SELECT meeting_date FROM agendas WHERE id = %s", (target_agenda_id,)
            ).fetchone()[0]
            conn.execute(
                "UPDATE agenda_items SET target_date = %s WHERE id = %s",
                (_advance_due_date(meeting_date or due, recurrence, recurrence_month, city_today(conn)), item_id),
            )
    else:
        placed_id = item_id
        _clear_item_minutes(conn, item_id)
        conn.execute(
            "UPDATE agenda_items SET agenda_id = %s, position = %s WHERE id = %s",
            (target_agenda_id, next_pos, item_id),
        )
    if section:
        conn.execute("UPDATE agenda_items SET section = %s WHERE id = %s", (section, placed_id))
    _log_agenda_event(conn, target_agenda_id, f'added "{title}" from Todos & Backlog', user["username"])
    _touch_agenda(conn, target_agenda_id)
    return placed_id


def _backlog_copy_sources(conn, item_id: int, copy: bool) -> list[tuple[tuple, list[tuple]]] | None:
    """Return what must be copied to assign the item, or None if the item itself moves."""
    item = conn.execute(
        "SELECT recurrence FROM agenda_items WHERE id = %s AND agenda_id IS NULL",
        (item_id,),
    ).fetchone()
    if not item:
        raise HTTPException(status_code=404, detail="Backlog item not found")
    # A recurring todo stays in the backlog; the agenda receives an instance of it.
    return _fetch_copy_sources(conn, [item_id]) if copy or item[0] != "none" else None


def assign_backlog_item_to_agenda(
    conn, item_id: int, agenda_id: int, user: dict, *, copy: bool = False, section: str = ""
) -> int:
    """Assign a backlog item inside the caller's transaction and return the agenda item's id.

    Recurring items keep their backlog entry (with the next due date) and add a copy, including
    attachments. Raises HTTPException if the item or agenda is missing or the agenda is finalized.
    """
    sources = _backlog_copy_sources(conn, item_id, copy)
    _require_agenda_not_finalized(conn, agenda_id, "Target agenda not found")
    prepared, copied_keys = (None, []) if sources is None else _copy_sources_in_storage(sources, agenda_id)
    try:
        return _place_backlog_item(
            conn, item_id, agenda_id, user, copy=copy, section=section.strip(), prepared=prepared
        )
    except Exception:
        if copied_keys:
            _remove_storage_objects(copied_keys)
        raise


@router.post("/backlog/{item_id}/assign")
def assign_backlog_item(
    item_id: int,
    body: MoveItemIn,
    user: dict = Depends(get_staff_user),
):
    with pool.connection() as conn:
        sources = _backlog_copy_sources(conn, item_id, body.copy)
        _require_agenda_not_finalized(conn, body.target_agenda_id, "Target agenda not found")
    # Copy attachments without holding a database connection.
    prepared, copied_keys = (
        (None, []) if sources is None else _copy_sources_in_storage(sources, body.target_agenda_id)
    )
    try:
        with pool.connection() as conn, conn.transaction():
            _place_backlog_item(
                conn, item_id, body.target_agenda_id, user, copy=body.copy, section="", prepared=prepared
            )
            return _load_backlog(conn)
    except Exception:
        if copied_keys:
            _remove_storage_objects(copied_keys)
        raise
