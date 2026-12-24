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

from datetime import date

from fastapi import HTTPException

from ... import audit, db, registry, storage
from ...auth import config as auth_config, roles as auth_roles
from ...auth.roles import has_permission
from ...auth.sessions import db_user_id
from ...db import pool
from ...offers import ArchivedRecord, RecordsArchive
from ...rows import Conn
from ...tool_call import ToolCall, ToolResult
from ...tool_helpers import (
    extract_search_terms,
    require_screen_limits,
    require_text,
)
from ...untrusted_text import wrap_untrusted
from . import helpers, member_names, queries, text_search
from .backlog import assign_backlog_item_to_agenda
from .council_submissions import (
    AcceptSubmissionIn,
    CouncilSubmissionIn,
    CouncilSubmissionPatch,
    DeclineSubmissionIn,
    accept_submission,
    decline_submission,
)
from .helpers import require_agenda_not_finalized, require_minutes_editable
from .models import AgendaIn, BacklogItemIn, BacklogItemPatch, ItemIn, ItemPatch, TextDocIn
from .item_documents import create_text_document
from .publishing import finalize_agenda, notify_agenda_finalized
from .services import add_backlog_item, remove_item, require_configured_body


def add_agenda_item_attachment_tool(args: dict, user: dict) -> tuple[dict, dict | None]:
    """Attach a text document to an agenda item outside an outer DB connection checkout."""
    if auth_config.is_demo_mode():
        return {"ok": False, "error": "Adding agenda item attachments is disabled in demo mode"}, None

    ag_id = int(args["agenda_id"])
    with db.pool.connection() as conn:
        ag_row = queries.agenda_details(conn, ag_id)
        if not ag_row:
            return {"ok": False, "error": f"Agenda #{ag_id} not found"}, None
        if args.get("item_id") is not None:
            it_row = queries.agenda_item(conn, ag_id, int(args["item_id"]))
        else:
            it_row = queries.newest_item(conn, ag_id)
        if not it_row:
            return {"ok": False, "error": f"No agenda item found on agenda #{ag_id}. Add an agenda item first."}, None
    item_id = it_row["id"]
    doc_title = str(args.get("title") or "").strip() or "Attachment"
    doc_content = str(args.get("content") or "").strip()
    if not doc_content:
        return {"ok": False, "error": "Attachment content cannot be empty"}, None
    create_text_document(
        ag_id,
        item_id,
        TextDocIn(title=doc_title, content=doc_content),
        user,
    )
    summary = f"Attached '{doc_title}' to '{it_row['title']}' on {ag_row['title']}"
    audit.record_audit(user["username"], "ai.add_agenda_item_attachment", "agenda_items", str(item_id), summary)
    return (
        {"ok": True, "agenda_id": ag_id, "item_id": item_id, "title": doc_title},
        {"tool": "add_agenda_item_attachment", "summary": summary, "route": f"/app/agendas/{ag_id}"},
    )


def create_agenda_tool(call: ToolCall) -> ToolResult:
    conn, name, args = call.conn, call.name, call.args
    title = str(args.get("title") or "").strip() or "Meeting Agenda"
    body = str(args.get("body") or "City Council").strip() or "City Council"
    mdate = date.fromisoformat(str(args["meeting_date"]).strip())
    mtime = str(args.get("meeting_time") or "6:30 PM").strip()
    require_configured_body(helpers.load_preferences(conn), body)
    require_screen_limits(AgendaIn, title=title, body=body, meeting_date=mdate, meeting_time=mtime)
    default_status = helpers.first_category_name(conn)
    row = queries.insert_agenda(
        conn,
        {"title": title, "body": body, "meeting_date": mdate, "meeting_time": mtime, "status": default_status},
        "id, title, body, meeting_date, meeting_time, status",
    )
    ag_id = row["id"]
    route = f"/app/agendas/{ag_id}"
    return (
        {"ok": True, "agenda_id": ag_id, "title": row["title"], "body": row["body"], "meeting_date": row["meeting_date"].isoformat(), "meeting_time": row["meeting_time"], "status": row["status"]},
        {"tool": name, "summary": f"Created agenda #{ag_id}: {row['title']} ({row['body']}, {row['meeting_date'].isoformat()} at {row['meeting_time']})", "route": route},
    )


def add_agenda_item_tool(call: ToolCall) -> ToolResult:
    conn, name, args, user = call.conn, call.name, call.args, call.user
    ag_id = int(args["agenda_id"])
    ag_exists = queries.agenda_details(conn, ag_id)
    if not ag_exists:
        return {"ok": False, "error": f"Agenda #{ag_id} not found"}, None
    final_cats = set(helpers.final_category_names(conn))
    ag_status = str(ag_exists["status"] or "")
    if ag_exists["finalized_at"] is not None or ag_status.lower().startswith("finalized") or ag_status in final_cats:
        return {
            "ok": False,
            "error": f"Agenda #{ag_id} ('{ag_exists['title']}') is finalized and cannot be modified.",
        }, None
    require_minutes_editable(conn, ag_id, user)
    title = str(args.get("title") or "").strip()
    section_name = str(args.get("section_name") or "New Business").strip()
    desc = str(args.get("description") or "").strip()
    require_text(title, "Item title is required")
    require_screen_limits(ItemIn, title=title, section=section_name, description=desc)
    sec_match = queries.section_end(conn, ag_id, section_name)
    if sec_match:
        section_name = sec_match["section"]
        insert_pos = int(sec_match["last_position"]) + 1
        queries.shift_items_down(conn, ag_id, insert_pos)
    else:
        insert_pos = queries.last_item_position(conn, ag_id) + 1
    item_id = queries.insert_item(
        conn, {"agenda_id": ag_id, "position": insert_pos, "title": title, "section": section_name, "description": desc}
    )
    helpers.touch_agenda(conn, ag_id)
    return (
        {"ok": True, "item_id": item_id, "agenda_id": ag_id, "title": title, "section_name": section_name},
        {"tool": name, "summary": f"Added item '{title}' to {ag_exists['title']}", "route": f"/app/agendas/{ag_id}"},
    )


def update_agenda_item_tool(call: ToolCall) -> ToolResult:
    conn, name, args, user = call.conn, call.name, call.args, call.user
    ag_id = int(args["agenda_id"])
    item_id = int(args["item_id"])
    ag_exists = queries.agenda_details(conn, ag_id)
    if not ag_exists:
        return {"ok": False, "error": f"Agenda #{ag_id} not found"}, None
    final_cats = set(helpers.final_category_names(conn))
    ag_status = str(ag_exists["status"] or "")
    if ag_exists["finalized_at"] is not None or ag_status.lower().startswith("finalized") or ag_status in final_cats:
        return {
            "ok": False,
            "error": f"Agenda #{ag_id} ('{ag_exists['title']}') is finalized and cannot be modified.",
        }, None
    require_minutes_editable(conn, ag_id, user)
    it_row = queries.agenda_item(conn, ag_id, item_id)
    if not it_row:
        return {"ok": False, "error": f"Agenda item #{item_id} not found on agenda #{ag_id}"}, None
    col_map = {
        "title": "title",
        "description": "description",
        "section_name": "section",
        "presenter": "presenter",
        "recommended_motion": "recommended_motion",
        "fiscal_impact": "fiscal_impact",
    }
    changes = {db_col: str(args[arg_k]).strip() for arg_k, db_col in col_map.items() if args.get(arg_k) is not None}
    if not changes:
        return {"ok": False, "error": "No fields provided to update"}, None
    require_screen_limits(ItemPatch, **changes)
    queries.update_item(conn, item_id, changes, agenda_id=ag_id)
    helpers.touch_agenda(conn, ag_id)
    new_title = str(args.get("title") or it_row["title"]).strip()
    return (
        {"ok": True, "item_id": item_id, "agenda_id": ag_id, "title": new_title},
        {"tool": name, "summary": f"Updated item #{item_id} ('{new_title}') on {ag_exists['title']}", "route": f"/app/agendas/{ag_id}"},
    )


def create_todo_tool(call: ToolCall) -> ToolResult:
    conn, name, args, username = call.conn, call.name, call.args, call.username
    title = str(args.get("title") or "").strip()
    due_raw = str(args.get("due_date") or "").strip()
    due_val = date.fromisoformat(due_raw) if due_raw else None
    notes = str(args.get("notes") or "").strip()
    require_text(title, "Item title is required")
    require_screen_limits(BacklogItemIn, title=title, description=notes, assigned_to=username)
    todo_id = add_backlog_item(conn, {
        "title": title, "description": notes, "target_date": due_val,
        "todo_status": "open", "assigned_to": username, "recurrence": "none",
    })
    return (
        {"ok": True, "todo_id": todo_id, "title": title, "due_date": due_val.isoformat() if due_val else None},
        {"tool": name, "summary": f"Added backlog todo: {title}", "route": "/app/backlog"},
    )


def list_agendas_tool(call: ToolCall) -> ToolResult:
    conn, args, user = call.conn, call.args, call.user
    lim = max(1, min(int(args.get("limit") or 8), 20))
    rows = queries.latest_agendas(conn, lim, published_only=not has_permission(user, "agendas.manage"))
    return (
        {
            "ok": True,
            "agendas": [
                {
                    "id": r["id"],
                    "title": r["title"],
                    "body": r["body"],
                    "meeting_date": r["meeting_date"].isoformat() if r["meeting_date"] else None,
                    "meeting_time": r["meeting_time"],
                    "status": r["status"],
                }
                for r in rows
            ],
        },
        None,
    )


def search_agendas_tool(call: ToolCall) -> ToolResult:
    conn, args, user = call.conn, call.args, call.user
    q = str(args.get("query") or "").strip()
    lim = max(1, min(int(args.get("limit") or 6), 15))
    if not q:
        return ({"ok": False, "error": "query is required"}, None)
    manages = has_permission(user, "agendas.manage")
    published_only = not manages
    terms = extract_search_terms(q) or [q]
    rows = text_search.search_agendas(conn, q, terms, lim, published_only=published_only)

    def _fallback_excerpt(full_text: str) -> str:
        if not full_text:
            return ""
        low = full_text.lower()
        for t in [q.lower(), *(t.lower() for t in terms)]:
            idx = low.find(t)
            if idx != -1:
                start = max(0, idx - 140)
                end = min(len(full_text), idx + len(t) + 220)
                return " ".join(full_text[start:end].split())
        return ""

    agendas_out = []
    for r in rows:
        item_rows = text_search.matching_items(conn, r["id"], terms, 4, published_only=published_only)
        p_snip = " ".join((r["packet_snip"] or "").split()) or _fallback_excerpt(r["uploaded_packet_text"] or "")
        m_snip = " ".join((r["minutes_snip"] or "").split()) or _fallback_excerpt(r["uploaded_minutes_text"] or "")
        agendas_out.append({
            "id": r["id"],
            "title": r["title"],
            "body": r["body"],
            "meeting_date": r["meeting_date"].isoformat() if r["meeting_date"] else None,
            "status": r["status"],
            # Only the screens for managing agendas show what the files were called.
            "uploaded_packet_name": wrap_untrusted(r["uploaded_packet_name"]) if manages else "",
            "uploaded_minutes_name": wrap_untrusted(r["uploaded_minutes_name"]) if manages else "",
            "packet_excerpt": wrap_untrusted(p_snip[:600]) if p_snip else "",
            "minutes_excerpt": wrap_untrusted(m_snip[:600]) if m_snip else "",
            "matched_items": [
                {"title": wrap_untrusted(ir["title"]), "section": ir["section"], "description": wrap_untrusted((ir["description"] or "")[:200])}
                for ir in item_rows
            ],
        })
    return ({"ok": True, "agendas": agendas_out}, None)


def get_agenda_details_tool(call: ToolCall) -> ToolResult:
    conn, args, user = call.conn, call.args, call.user
    ag_id = int(args["agenda_id"])
    ag = queries.agenda_details(conn, ag_id, published_only=not has_permission(user, "agendas.manage"))
    if not ag:
        return {"ok": False, "error": f"Agenda #{ag_id} not found"}, None
    rows = queries.agenda_items(conn, ag_id)
    # Before the text is marked, so that the sign-in names in it are still found.
    items = member_names.with_public_names(conn, [dict(zip(r.keys(), r, strict=True)) for r in rows])
    return (
        {
            "ok": True,
            "agenda": {
                "id": ag["id"],
                "title": ag["title"],
                "body": ag["body"],
                "meeting_date": ag["meeting_date"].isoformat() if ag["meeting_date"] else None,
                "meeting_time": ag["meeting_time"],
                "status": ag["status"],
                "finalized_at": ag["finalized_at"].isoformat() if ag["finalized_at"] else None,
                "minutes_status": ag["minutes_status"],
                "items": [
                    {"id": it["id"], "position": it["position"], "section": it["section"], "title": wrap_untrusted(it["title"]), "description": wrap_untrusted((it["description"] or "")[:300]), "presenter": wrap_untrusted(it["presenter"]), "recommended_motion": wrap_untrusted(it["recommended_motion"])}
                    for it in items
                ],
            },
        },
        None,
    )


def list_backlog_todos_tool(call: ToolCall) -> ToolResult:
    conn, args = call.conn, call.args
    q = str(args.get("query") or "").strip()
    st_f = str(args.get("status") or "").strip().lower()
    rows = queries.find_backlog_items(conn, q, st_f, 20)
    return (
        {
            "ok": True,
            "todos": [
                {
                    "id": r["id"],
                    "title": wrap_untrusted(r["title"]),
                    "description": wrap_untrusted((r["description"] or "")[:250]),
                    "target_body": r["target_body"],
                    "target_date": r["target_date"].isoformat() if r["target_date"] else None,
                    "status": r["todo_status"],
                    "assigned_to": r["assigned_to"],
                }
                for r in rows
            ],
        },
        None,
    )


def check_agenda_mutable(conn: Conn, agenda_id: int, user: dict) -> str | None:
    try:
        require_agenda_not_finalized(conn, agenda_id, f"Agenda #{agenda_id} not found")
        require_minutes_editable(conn, agenda_id, user)
    except HTTPException as exc:
        return str(exc.detail)
    return None


def delete_agenda_item_tool(args: dict, user: dict) -> tuple[dict, dict | None]:
    """Delete an agenda item inside a transaction and remove attached S3 objects post-commit."""

    if auth_config.is_demo_mode():
        return {"ok": False, "error": "Deleting agenda items is disabled in demo mode"}, None
    ag_id, item_id = int(args["agenda_id"]), int(args["item_id"])
    keys: list[str] = []
    with db.pool.connection() as conn, conn.transaction():
        err = check_agenda_mutable(conn, ag_id, user)
        if err:
            return {"ok": False, "error": err}, None
        removed = remove_item(conn, ag_id, item_id)
        if not removed:
            return {"ok": False, "error": f"Item #{item_id} not found on agenda #{ag_id}"}, None
        deleted_title, keys = removed
        keys = [k for k in keys if k]
        if keys:
            still_referenced = queries.object_keys_in_use(conn, keys)
            keys = [k for k in keys if k not in still_referenced]
        audit.record_audit(
            user["username"],
            "agenda.item_deleted",
            "agenda_items",
            str(item_id),
            f"Deleted item '{deleted_title}' from agenda #{ag_id} via AI assistant",
            conn=conn,
        )
    if keys:
        storage.remove_storage_objects(keys)
    return (
        {"ok": True, "agenda_id": ag_id, "deleted_item_id": item_id},
        {"tool": "delete_agenda_item", "summary": f"Deleted item '{deleted_title}' from agenda #{ag_id}", "route": f"/app/agendas/{ag_id}"},
    )


def merge_agenda_items_tool(call: ToolCall) -> ToolResult:
    conn, name, args, user = call.conn, call.name, call.args, call.user
    if auth_config.is_demo_mode():
        return {"ok": False, "error": "Merging agenda items is disabled in demo mode"}, None
    ag_id = int(args["agenda_id"])
    err = check_agenda_mutable(conn, ag_id, user)
    if err:
        return {"ok": False, "error": err}, None
    keep_id = int(args["keep_item_id"])
    rem_id = int(args["remove_item_id"])
    if keep_id == rem_id:
        return {"ok": False, "error": "keep_item_id and remove_item_id must be different"}, None
    keep_row = queries.agenda_item(conn, ag_id, keep_id)
    rem_row = queries.agenda_item(conn, ag_id, rem_id)
    if not keep_row or not rem_row:
        return {"ok": False, "error": f"Both items (#{keep_id}, #{rem_id}) must exist on agenda #{ag_id}"}, None
    new_title = str(args["title"]).strip()
    changes = {"title": new_title}
    changes.update(
        (k, str(args[k]).strip())
        for k in ("description", "recommended_motion", "fiscal_impact")
        if args.get(k) is not None
    )
    require_text(new_title, "Item title is required")
    require_screen_limits(ItemPatch, **changes)
    queries.update_item(conn, keep_id, changes, agenda_id=ag_id)
    queries.move_item_documents(conn, rem_id, keep_id)
    queries.delete_item(conn, rem_id, ag_id)
    helpers.renumber_items(conn, ag_id)
    helpers.touch_agenda(conn, ag_id)
    return (
        {"ok": True, "agenda_id": ag_id, "kept_item_id": keep_id, "removed_item_id": rem_id, "title": new_title},
        {"tool": name, "summary": f"Merged '{rem_row['title']}' into '{new_title}' on agenda #{ag_id}", "route": f"/app/agendas/{ag_id}"},
    )


def update_todo_tool(call: ToolCall) -> ToolResult:
    conn, name, args = call.conn, call.name, call.args
    tid = int(args["todo_id"])
    changes: dict = {}
    if args.get("todo_status") is not None:
        tstat = str(args["todo_status"]).strip().lower()
        valid_todo_statuses = ("open", "in_progress", "done")
        if tstat not in valid_todo_statuses:
            return {"ok": False, "error": f"Invalid todo_status '{tstat}'. Must be one of: {', '.join(valid_todo_statuses)}"}, None
        changes["todo_status"] = tstat
    for k, col in [("title", "title"), ("assigned_to", "assigned_to"), ("notes", "description")]:
        if args.get(k) is not None:
            changes[col] = str(args[k]).strip()
    if args.get("due_date"):
        changes["target_date"] = date.fromisoformat(str(args["due_date"]).strip())
    if not changes:
        return {"ok": False, "error": "No fields provided to update"}, None
    if "title" in changes:
        require_text(changes["title"], "Item title cannot be empty")
    require_screen_limits(BacklogItemPatch, **changes)
    row = queries.update_item(conn, tid, changes, agenda_id=None, returning="id, title, todo_status")
    if not row:
        return {"ok": False, "error": f"Backlog todo #{tid} not found"}, None
    return (
        {"ok": True, "todo_id": row["id"], "title": row["title"], "todo_status": row["todo_status"]},
        {"tool": name, "summary": f"Updated todo '{row['title']}' ({row['todo_status']})", "route": "/app/backlog"},
    )


def list_council_submissions_tool(call: ToolCall) -> ToolResult:
    conn, args, user = call.conn, call.args, call.user
    lim = max(1, min(int(args.get("limit") or 12), 25))
    st = str(args.get("status") or "").strip().lower()
    rows = queries.newest_submissions(conn, user["id"], st, lim, everyones=has_permission(user, "agendas.manage"))
    return (
        {"ok": True, "submissions": [{"id": r["id"], "title": wrap_untrusted(r["title"]), "section": wrap_untrusted(r["section"]), "submitted_by": r["submitted_username"], "status": r["status"], "target_date": r["target_date"].isoformat() if r["target_date"] else None, "description": wrap_untrusted((r["description"] or "")[:500])} for r in rows]},
        None,
    )


def propose_agenda_item_tool(call: ToolCall) -> ToolResult:
    conn, name, args, user, username = call.conn, call.name, call.args, call.user, call.username
    title = str(args.get("title") or "").strip()
    if not title:
        return {"ok": False, "error": "Proposal title is required"}, None
    desc = str(args.get("description") or "").strip()
    sec = str(args.get("section") or "New Business").strip() or "New Business"
    motion = str(args.get("recommended_motion") or "").strip()
    fiscal = str(args.get("fiscal_impact") or "").strip()
    tdate = date.fromisoformat(str(args["target_date"]).strip()) if args.get("target_date") else None
    tnote = str(args.get("target_note") or "").strip()
    existing = queries.pending_submission_titled(conn, user["id"], title)
    if existing:
        return {
            "ok": False,
            "error": f"You already have a pending proposal titled '{title}' (submission_id={existing['id']}). Use update_council_submission to change it.",
        }, None
    values = {
        "title": title, "description": desc, "section": sec, "recommended_motion": motion,
        "fiscal_impact": fiscal, "target_date": tdate, "target_note": tnote,
    }
    require_screen_limits(CouncilSubmissionIn, **values)
    row = queries.insert_submission(
        conn, {"submitted_by": db_user_id(user), "submitted_username": username, **values, "status": "pending"}
    )
    return (
        {"ok": True, "submission_id": row["id"], "title": title, "status": "pending"},
        {"tool": name, "summary": f"Submitted agenda proposal '{title}'", "route": "/app/council"},
    )


def update_council_submission_tool(call: ToolCall) -> ToolResult:
    conn, name, args, user = call.conn, call.name, call.args, call.user
    sid = int(args["submission_id"])
    sub = queries.lock_submission(conn, sid)
    if not sub:
        return {"ok": False, "error": f"Submission #{sid} not found"}, None
    if not ("agendas.manage" in (user.get("permissions") or []) or "*" in (user.get("permissions") or []) or user.get("role") == "admin") and sub["submitted_by"] != user.get("id"):
        return {"ok": False, "error": "You may only edit your own submissions"}, None
    if sub["status"] != "pending":
        return {"ok": False, "error": "Only pending submissions can be edited"}, None
    changes: dict = {}
    for col in ("title", "description", "section", "recommended_motion", "fiscal_impact", "target_note"):
        if args.get(col) is not None:
            val = str(args[col]).strip()
            if col == "title" and not val:
                return {"ok": False, "error": "Proposal title cannot be empty"}, None
            changes[col] = val
    if args.get("target_date") is not None:
        raw_td = str(args["target_date"]).strip()
        changes["target_date"] = date.fromisoformat(raw_td) if raw_td else None
    if not changes:
        return {"ok": False, "error": "No fields provided to update"}, None
    require_screen_limits(CouncilSubmissionPatch, **changes)
    queries.update_submission(conn, sid, changes)
    new_title = str(args.get("title") or sub["title"]).strip()
    return (
        {"ok": True, "submission_id": sid, "title": new_title, "status": "pending"},
        {"tool": name, "summary": f"Updated agenda proposal '{new_title}'", "route": "/app/council"},
    )


def archive_item_to_records_tool(call: ToolCall) -> ToolResult:
    conn, name, args, user, username = call.conn, call.name, call.args, call.user, call.username
    if auth_config.is_demo_mode():
        return {"ok": False, "error": "Archiving agenda items is disabled in demo mode"}, None
    records = registry.find_offer(RecordsArchive)
    if not records:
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
    doc_id, dnum = records.archive_with_number(conn, ArchivedRecord(
        doc_number="",
        category=cat,
        title=it["title"],
        counterparty="",
        effective_date="",
        expiration_date="",
        notes=it["description"] or "",
        is_public=is_public,
        files=[],
    ), created_by=username)
    return (
        {"ok": True, "doc_id": doc_id, "doc_number": dnum, "title": it["title"], "is_public": is_public},
        {"tool": name, "summary": f"Archived '{it['title']}' to Records ({dnum})", "route": "/app/records-repo"},
    )


def finalize_agenda_tool(args: dict, user: dict) -> tuple[dict, dict | None]:
    with pool.connection() as conn, conn.transaction():
        agenda, newly_finalized = finalize_agenda(conn, int(args["agenda_id"]), user)
        if newly_finalized:
            notify_agenda_finalized(agenda, user, conn=conn)
    verb = "Finalized agenda" if newly_finalized else "Already finalized: agenda"
    return (
        {"ok": True, "agenda_id": agenda["id"], "title": agenda["title"], "status": agenda["status"]},
        {"summary": f"{verb} #{agenda['id']}: {agenda['title']}", "route": f"/app/agendas/{agenda['id']}"},
    )


def assign_todo_to_agenda_tool(args: dict, user: dict) -> tuple[dict, dict | None]:
    agenda_id = int(args["agenda_id"])
    section = str(args.get("section_name") or "").strip() or "New Business"
    with pool.connection() as conn, conn.transaction():
        item_id = assign_backlog_item_to_agenda(conn, int(args["todo_id"]), agenda_id, user, section=section)
        title = queries.item_title(conn, item_id)
    return (
        {"ok": True, "item_id": item_id, "agenda_id": agenda_id, "title": title},
        {"summary": f"Assigned '{title}' to agenda #{agenda_id}", "route": f"/app/agendas/{agenda_id}"},
    )


def decide_council_submission_tool(args: dict, user: dict) -> tuple[dict, dict | None]:
    decision = str(args["decision"]).strip().lower()
    if decision not in ("accept", "decline"):
        return {"ok": False, "error": "Invalid decision. Must be 'accept' or 'decline'."}, None
    sub_id = int(args["submission_id"])
    if decision == "decline":
        decline_submission(
            sub_id, DeclineSubmissionIn(review_note=str(args.get("review_note") or "")), user
        )
        return (
            {"ok": True, "submission_id": sub_id, "status": "declined"},
            {"summary": f"Declined submission #{sub_id}", "route": "/app/council"},
        )
    if args.get("agenda_id") is None:
        return {"ok": False, "error": "agenda_id is required to accept a submission"}, None
    res = accept_submission(sub_id, AcceptSubmissionIn(agenda_id=int(args["agenda_id"])), user)
    return (
        {"ok": True, "submission_id": sub_id, **res},
        {
            "summary": f"Accepted submission #{sub_id} onto agenda #{res['agenda_id']}",
            "route": f"/app/agendas/{res['agenda_id']}",
        },
    )
