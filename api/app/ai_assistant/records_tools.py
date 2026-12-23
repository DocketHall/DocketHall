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

"""Assistant tools for public records and records requests."""
from __future__ import annotations

import logging
import secrets
from psycopg import sql

from ..auth.roles import has_permission
from ..civic_time import city_today
from ..record_queries import insert_record, number_record
from ..records import RecordCreateIn
from .tool_helpers import (
    require_screen_limits,
    extract_document_text,
    extract_search_terms,
    read_storage_object_limited,
)
from ..untrusted_text import wrap_untrusted
from ..tool_call import ToolCall, ToolHandler, ToolResult
from .. import agendas, db, storage, registry
from ..auth import config as auth_config, roles as auth_roles

logger = logging.getLogger(__name__)


def _read_record_file_from_storage(fid: int, fname_doc: str, ctype: str, obj_key: str) -> tuple[dict, None]:
    bucket = agendas.document_bucket()
    try:
        obj = storage.get_storage_client().get_object(bucket, obj_key)
        try:
            data = read_storage_object_limited(obj)
        finally:
            obj.close()
            obj.release_conn()
        text, truncated = extract_document_text(fname_doc, ctype, data)
    except ValueError as exc:
        return ({"ok": False, "error": str(exc)}, None)
    except Exception:
        logger.warning("Unable to read repository file id=%s", fid, exc_info=True)
        return ({"ok": False, "error": f"Unable to read file {fname_doc}"}, None)
    return (
        {
            "ok": True,
            "file_id": fid,
            "filename": fname_doc,
            "text": wrap_untrusted(text),
            "truncated": truncated,
        },
        None,
    )


def read_record_file_tool(args: dict, user: dict) -> tuple[dict, None]:
    fid = int(args.get("file_id"))
    pub_only = not has_permission(user, "records.manage")
    pub_vis_d = " AND d.is_public = TRUE AND NOT (d.auto_unpublish_on_expire = TRUE AND d.expiration_date <> '' AND d.expiration_date < %s)"
    with db.pool.connection() as conn:
        frow = conn.execute(
            "SELECT f.filename, f.content_type, f.object_key "
            "FROM repository_files f "
            "JOIN repository_documents d ON d.id = f.document_id "
            "WHERE f.id = %s" + (pub_vis_d if pub_only else ""),
            (fid, city_today(conn).isoformat()) if pub_only else (fid,),
        ).fetchone()
    if not frow:
        return ({"ok": False, "error": f"File id {fid} not found"}, None)
    return _read_record_file_from_storage(fid, frow["filename"], frow["content_type"] or "", frow["object_key"])


def _search_records(call: ToolCall) -> ToolResult:
    conn, args, user = call.conn, call.args, call.user
    q = str(args.get("query") or "").strip()
    terms = extract_search_terms(q)
    pub_only = not has_permission(user, "records.manage")
    today = city_today(conn).isoformat()
    pub_vis_expr = f"is_public = TRUE AND NOT (auto_unpublish_on_expire = TRUE AND expiration_date <> '' AND expiration_date < '{today}')"
    pub_vis_d = f"d.is_public = TRUE AND NOT (d.auto_unpublish_on_expire = TRUE AND d.expiration_date <> '' AND d.expiration_date < '{today}')"
    pub_sql_d = sql.SQL(f" AND {pub_vis_d}") if pub_only else sql.SQL("")
    if not terms:
        rows = conn.execute(
            sql.SQL(
                "SELECT id, doc_number, category, title, notes, tags, is_public FROM repository_documents "
                "{}ORDER BY id DESC LIMIT 10"
            ).format(sql.SQL(f"WHERE {pub_vis_expr} ") if pub_only else sql.SQL(""))
        ).fetchall()
    else:
        if pub_only:
            conds = sql.SQL(" OR ").join(
                sql.SQL("(d.title ILIKE %s OR d.tags ILIKE %s OR d.doc_number ILIKE %s OR f.filename ILIKE %s)")
                for _ in terms
            )
            params = []
            for t in terms:
                like = f"%{t}%"
                params.extend([like, like, like, like])
        else:
            conds = sql.SQL(" OR ").join(
                sql.SQL("(d.title ILIKE %s OR d.notes ILIKE %s OR d.tags ILIKE %s OR d.doc_number ILIKE %s OR f.filename ILIKE %s)")
                for _ in terms
            )
            params = []
            for t in terms:
                like = f"%{t}%"
                params.extend([like, like, like, like, like])
        rows = conn.execute(
            sql.SQL(
                "SELECT DISTINCT d.id, d.doc_number, d.category, d.title, d.notes, d.tags, d.is_public "
                "FROM repository_documents d LEFT JOIN repository_files f ON f.document_id = d.id "
                "WHERE ({}){} ORDER BY d.id DESC LIMIT 10"
            ).format(conds, pub_sql_d),
            tuple(params),
        ).fetchall()
    records = []
    for r in rows:
        files = conn.execute(
            "SELECT id, filename, content_type, size_bytes FROM repository_files WHERE document_id = %s ORDER BY id ASC",
            (r["id"],),
        ).fetchall()
        records.append({
            "id": r["id"],
            "doc_number": r["doc_number"],
            "category": r["category"],
            "title": wrap_untrusted(r["title"]),
            "notes": "" if pub_only else wrap_untrusted((r["notes"] or "")[:500]),
            "tags": r["tags"] or "",
            "is_public": r["is_public"],
            "files": [
                {"file_id": f["id"], "filename": f["filename"], "content_type": f["content_type"], "size_bytes": f["size_bytes"]}
                for f in files
            ],
        })
    return ({"ok": True, "records": records}, None)


def _list_foia_requests(call: ToolCall) -> ToolResult:
    conn, args = call.conn, call.args
    q = str(args.get("query") or "").strip()
    st_f = str(args.get("status") or "").strip().lower()
    like = f"%{q}%"
    rows = conn.execute(
        "SELECT request_number, requester_name, subject, department, status, due_date, assigned_to "
        "FROM public_records_requests "
        "WHERE (%s = '' OR request_number ILIKE %s OR subject ILIKE %s OR requester_name ILIKE %s) "
        "AND (%s = '' OR LOWER(status) = %s) ORDER BY id DESC LIMIT 15",
        (q, like, like, like, st_f, st_f),
    ).fetchall()
    return (
        {
            "ok": True,
            "foia_requests": [
                {"request_number": r["request_number"], "requester_name": wrap_untrusted(r["requester_name"]), "subject": wrap_untrusted(r["subject"]), "department": r["department"], "status": r["status"], "due_date": r["due_date"], "assigned_to": r["assigned_to"]}
                for r in rows
            ],
        },
        None,
    )


def _archive_item_to_records(call: ToolCall) -> ToolResult:
    conn, name, args, user, username = call.conn, call.name, call.args, call.user, call.username
    if auth_config.is_demo_mode():
        return {"ok": False, "error": "Archiving agenda items is disabled in demo mode"}, None
    if not registry.is_module_enabled("records"):
        return {"ok": False, "error": "The 'records' module is currently disabled."}, None
    if not auth_roles.has_permission(user, "records.manage"):
        return {"ok": False, "error": "Insufficient permissions: records.manage required"}, None
    ag_id, item_id = int(args["agenda_id"]), int(args["item_id"])
    cat = str(args.get("category") or "").strip() or "Resolution"
    is_public = bool(args["is_public"]) if args.get("is_public") is not None else False
    it = conn.execute(
        "SELECT i.title, i.description, a.finalized_at, a.status "
        "FROM agenda_items i JOIN agendas a ON a.id = i.agenda_id "
        "WHERE i.id = %s AND i.agenda_id = %s",
        (item_id, ag_id),
    ).fetchone()
    if not it:
        return {"ok": False, "error": f"Item #{item_id} not found on agenda #{ag_id}"}, None
    is_finalized = bool(it["finalized_at"] is not None or str(it["status"] or "").lower().startswith("finalized"))
    if is_public and not is_finalized:
        return {"ok": False, "error": "Cannot publish an unfinalized draft agenda item publicly; finalize the agenda first or set is_public=false."}, None
    notes = it["description"] or ""
    require_screen_limits(RecordCreateIn, title=it["title"], category=cat, notes=notes)
    year = city_today(conn).year
    doc_id = insert_record(conn, {
        "doc_number": f"REC-{year}-TMP-{secrets.token_hex(4).upper()}",
        "category": cat,
        "title": it["title"],
        "notes": notes,
        "is_public": is_public,
        "created_by": username,
    })
    dnum = number_record(conn, doc_id, year)
    return (
        {"ok": True, "doc_id": doc_id, "doc_number": dnum, "title": it["title"], "is_public": is_public},
        {"tool": name, "summary": f"Archived '{it['title']}' to Records ({dnum})", "route": "/app/records-repo"},
    )


TOOLS: dict[str, ToolHandler] = {
    "search_records": _search_records,
    "list_foia_requests": _list_foia_requests,
    "archive_item_to_records": _archive_item_to_records,
}
