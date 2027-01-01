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


"""What the assistant's tools for this module do. ``tools.py`` says who may use each."""
from __future__ import annotations

import logging

from ...values.dates import day_text
from ... import db, storage
from ...auth.roles import has_permission
from ...db import pool
from ...registry.tool_call import ToolCall, ToolResult
from ...registry.tool_helpers import (
    extract_document_text,
    extract_search_terms,
    read_storage_object_limited,
    sent_args,
    text_arg,
)
from ...text.untrusted_text import wrap_untrusted
from .queries import find_request_by_number, matching_requests
from .requests import FOIA_STATUSES, edit_foia_request
from .models import FoiaRequestPatch, RecordCreateIn, RecordPatchIn
from .documents import add_record, edit_record, readable_file, search_records
from ...text.words import in_sentence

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
        return ({"ok": False, "error": f"Unable to read file {fid}"}, None)
    return (
        {
            "ok": True,
            "file_id": fid,
            "filename": wrap_untrusted(fname_doc),
            "text": wrap_untrusted(text),
            "truncated": truncated,
        },
        None,
    )


def read_record_file_tool(args: dict, user: dict) -> tuple[dict, None]:
    fid = int(args["file_id"])
    with db.pool.connection() as conn:
        frow = readable_file(conn, fid, include_internal=has_permission(user, "records.manage"))
    if not frow:
        return ({"ok": False, "error": f"File id {fid} not found"}, None)
    return _read_record_file_from_storage(fid, frow["filename"], frow["content_type"] or "", frow["object_key"])


def search_records_tool(call: ToolCall) -> ToolResult:
    conn, args, user = call.conn, call.args, call.user
    terms = extract_search_terms(str(args.get("query") or "").strip())
    records = [
        {
            "id": r["id"],
            "doc_number": r["doc_number"],
            "category": r["category"],
            "title": wrap_untrusted(r["title"]),
            "notes": wrap_untrusted((r["notes"] or "")[:500]),
            "tags": r["tags"] or "",
            "is_public": r["is_public"],
            "files": [
                {"file_id": f["id"], "filename": wrap_untrusted(f["filename"]), "content_type": f["content_type"], "size_bytes": f["size_bytes"]}
                for f in r["files"]
            ],
        }
        for r in search_records(conn, terms, include_internal=has_permission(user, "records.manage"))
    ]
    return ({"ok": True, "records": records}, None)


def list_foia_requests_tool(call: ToolCall) -> ToolResult:
    conn, args = call.conn, call.args
    q = str(args.get("query") or "").strip()
    st_f = str(args.get("status") or "").strip().lower()
    rows = matching_requests(conn, status=st_f, words=q, limit=15, offset=0)
    return (
        {
            "ok": True,
            "foia_requests": [
                {"request_number": r["request_number"], "requester_name": wrap_untrusted(r["requester_name"]), "subject": wrap_untrusted(r["subject"]), "department": wrap_untrusted(r["department"]), "status": r["status"], "due_date": day_text(r["due_date"]), "assigned_to": r["assigned_to"]}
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
        found = find_request_by_number(conn, number)
    if not found:
        return {"ok": False, "error": f"FOIA request {number} not found"}, None
    row = edit_foia_request(found["id"], FoiaRequestPatch(**fields), user)
    return (
        {"ok": True, "request_id": row["id"], "request_number": row["request_number"], "status": row["status"]},
        {"summary": f"Updated FOIA {row['request_number']} ({in_sentence('records_request_status', row['status'])})", "route": "/app/records-repo"},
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
