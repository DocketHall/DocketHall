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


"""What the assistant's tools for this module do. ``records_tools.py`` says who may use each."""
from __future__ import annotations

import logging

from psycopg import sql

from .. import db, storage
from ..auth.roles import has_permission
from ..civic_time import city_today
from ..db import pool
from ..records import (
    FOIA_STATUSES,
    FoiaRequestPatch,
    RecordCreateIn,
    RecordPatchIn,
    add_record,
    edit_foia_request,
    edit_record,
)
from ..tool_call import ToolCall, ToolResult
from ..tool_helpers import (
    extract_document_text,
    extract_search_terms,
    read_storage_object_limited,
    sent_args,
    text_arg,
)
from ..untrusted_text import wrap_untrusted

logger = logging.getLogger(__name__)


def _read_record_file_from_storage(fid: int, fname_doc: str, ctype: str, obj_key: str) -> tuple[dict, None]:
    bucket = storage.document_bucket()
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
    fid = int(args["file_id"])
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


def search_records_tool(call: ToolCall) -> ToolResult:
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


def list_foia_requests_tool(call: ToolCall) -> ToolResult:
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


def update_foia_request_tool(args: dict, user: dict) -> tuple[dict, dict | None]:
    fields = {k: str(args[k]) for k in ("status", "assigned_to", "response_notes") if args.get(k) is not None}
    status = fields.get("status", "").strip().lower()
    if "status" in fields and status not in FOIA_STATUSES:
        return {"ok": False, "error": f"Invalid status '{status}'. Must be one of: {', '.join(FOIA_STATUSES)}"}, None
    fee = args.get("fee_estimate") if args.get("fee_estimate") is not None else args.get("estimated_fee")
    if fee is not None:
        fields["fee_estimate"] = str(fee)
    number = str(args["request_number"]).strip()
    with pool.connection() as conn:
        found = conn.execute(
            "SELECT id FROM public_records_requests WHERE request_number = %s", (number,)
        ).fetchone()
    if not found:
        return {"ok": False, "error": f"FOIA request {number} not found"}, None
    row = edit_foia_request(found["id"], FoiaRequestPatch(**fields), user)
    return (
        {"ok": True, "request_id": row["id"], "request_number": row["request_number"], "status": row["status"]},
        {"summary": f"Updated FOIA {row['request_number']} ({row['status']})", "route": "/app/records-repo"},
    )


def create_public_record_tool(args: dict, user: dict) -> tuple[dict, dict | None]:
    row = add_record(
        RecordCreateIn(
            title=text_arg(args, "title"),
            category=text_arg(args, "category", "Policy"),
            counterparty=text_arg(args, "counterparty"),
            notes=text_arg(args, "notes"),
            is_public=bool(args.get("is_public")),
        ),
        user,
    )
    return (
        {"ok": True, "record_id": row["id"], "doc_number": row["doc_number"], "title": row["title"], "category": row["category"], "is_public": row["is_public"]},
        {"summary": f"Created {row['category']} {row['doc_number']}: {row['title']}", "route": "/app/records-repo"},
    )


def update_public_record_tool(args: dict, user: dict) -> tuple[dict, dict | None]:
    fields: dict = sent_args(args, "title", "category", "notes")
    if args.get("is_public") is not None:
        fields["is_public"] = bool(args["is_public"])
    if not fields:
        return {"ok": False, "error": "No fields provided to update"}, None
    row = edit_record(int(args["doc_id"]), RecordPatchIn(**fields), user)
    return (
        {"ok": True, "doc_id": row["id"], "doc_number": row["doc_number"], "title": row["title"], "is_public": row["is_public"]},
        {"summary": f"Updated record {row['doc_number']} ('{row['title']}')", "route": "/app/records-repo"},
    )
