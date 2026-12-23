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

"""Extended AI Assistant tool declarations and handlers covering all DocketHall modules."""
from __future__ import annotations

from datetime import date
from psycopg import sql

from ..civic_time import city_today
from ..tool_call import ToolCall, ToolHandler, ToolResult, dispatch


def _check_agenda_mutable(conn, agenda_id: int, user: dict) -> str | None:
    from fastapi import HTTPException
    from ..agendas.helpers import _require_agenda_not_finalized, _require_minutes_editable

    try:
        _require_agenda_not_finalized(conn, agenda_id, f"Agenda #{agenda_id} not found")
        _require_minutes_editable(conn, agenda_id, user)
    except HTTPException as exc:
        return str(exc.detail)
    return None


def delete_agenda_item_tool(args: dict, user: dict) -> tuple[dict, dict | None]:
    """Delete an agenda item inside a transaction and remove attached S3 objects post-commit."""
    from ..auth import is_demo_mode
    from ..audit import record_audit
    from ..agendas.helpers import _renumber_items, _touch_agenda
    from ..agendas.schema import _remove_storage_objects
    from ..db import pool

    if is_demo_mode():
        return {"ok": False, "error": "Deleting agenda items is disabled in demo mode"}, None
    ag_id, item_id = int(args["agenda_id"]), int(args["item_id"])
    keys: list[str] = []
    with pool.connection() as conn, conn.transaction():
        err = _check_agenda_mutable(conn, ag_id, user)
        if err:
            return {"ok": False, "error": err}, None
        keys = [
            r[0]
            for r in conn.execute(
                "SELECT object_key FROM agenda_documents WHERE agenda_item_id = %s AND object_key <> '' FOR UPDATE",
                (item_id,),
            ).fetchall()
        ]
        row = conn.execute(
            "DELETE FROM agenda_items WHERE id = %s AND agenda_id = %s RETURNING title",
            (item_id, ag_id),
        ).fetchone()
        if not row:
            return {"ok": False, "error": f"Item #{item_id} not found on agenda #{ag_id}"}, None
        _renumber_items(conn, ag_id)
        _touch_agenda(conn, ag_id)
        if keys:
            still_referenced = {
                r[0]
                for r in conn.execute(
                    "SELECT object_key FROM agenda_documents WHERE object_key = ANY(%s)",
                    (keys,),
                ).fetchall()
            }
            keys = [k for k in keys if k not in still_referenced]
        record_audit(
            user["username"],
            "agenda.item_deleted",
            "agenda_items",
            str(item_id),
            f"Deleted item '{row[0]}' from agenda #{ag_id} via AI assistant",
            conn=conn,
        )
    if keys:
        _remove_storage_objects(keys)
    return (
        {"ok": True, "agenda_id": ag_id, "deleted_item_id": item_id},
        {"tool": "delete_agenda_item", "summary": f"Deleted item '{row[0]}' from agenda #{ag_id}", "route": f"/app/agendas/{ag_id}"},
    )


def _delete_agenda_item(call: ToolCall) -> ToolResult:
    args, user = call.args, call.user
    return delete_agenda_item_tool(args, user)


def _merge_agenda_items(call: ToolCall) -> ToolResult:
    conn, name, args, user = call.conn, call.name, call.args, call.user
    from ..auth import is_demo_mode
    if is_demo_mode():
        return {"ok": False, "error": "Merging agenda items is disabled in demo mode"}, None
    ag_id = int(args["agenda_id"])
    err = _check_agenda_mutable(conn, ag_id, user)
    if err:
        return {"ok": False, "error": err}, None
    keep_id = int(args["keep_item_id"])
    rem_id = int(args["remove_item_id"])
    if keep_id == rem_id:
        return {"ok": False, "error": "keep_item_id and remove_item_id must be different"}, None
    keep_row = conn.execute("SELECT id, title FROM agenda_items WHERE id = %s AND agenda_id = %s", (keep_id, ag_id)).fetchone()
    rem_row = conn.execute("SELECT id, title FROM agenda_items WHERE id = %s AND agenda_id = %s", (rem_id, ag_id)).fetchone()
    if not keep_row or not rem_row:
        return {"ok": False, "error": f"Both items (#{keep_id}, #{rem_id}) must exist on agenda #{ag_id}"}, None
    new_title = str(args["title"]).strip()
    sets: list[sql.Composable] = [sql.SQL("title = %s")]
    params: list = [new_title]
    for k, col in [("description", "description"), ("recommended_motion", "recommended_motion"), ("fiscal_impact", "fiscal_impact")]:
        if args.get(k) is not None:
            sets.append(sql.SQL("{} = %s").format(sql.Identifier(col)))
            params.append(str(args[k]).strip())
    params.extend([keep_id, ag_id])
    conn.execute(
        sql.SQL("UPDATE agenda_items SET {} WHERE id = %s AND agenda_id = %s").format(sql.SQL(", ").join(sets)),
        tuple(params),
    )
    next_doc_pos = conn.execute("SELECT COALESCE(MAX(position), 0) FROM agenda_documents WHERE agenda_item_id = %s", (keep_id,)).fetchone()[0]
    conn.execute(
        "UPDATE agenda_documents SET agenda_item_id = %s, position = position + %s WHERE agenda_item_id = %s",
        (keep_id, next_doc_pos, rem_id),
    )
    conn.execute("DELETE FROM agenda_items WHERE id = %s AND agenda_id = %s", (rem_id, ag_id))
    from ..agendas.helpers import _renumber_items, _touch_agenda
    _renumber_items(conn, ag_id)
    _touch_agenda(conn, ag_id)
    return (
        {"ok": True, "agenda_id": ag_id, "kept_item_id": keep_id, "removed_item_id": rem_id, "title": new_title},
        {"tool": name, "summary": f"Merged '{rem_row[1]}' into '{new_title}' on agenda #{ag_id}", "route": f"/app/agendas/{ag_id}"},
    )


def _update_todo(call: ToolCall) -> ToolResult:
    conn, name, args = call.conn, call.name, call.args
    tid = int(args["todo_id"])
    sets, params = [], []
    if args.get("todo_status") is not None:
        tstat = str(args["todo_status"]).strip().lower()
        valid_todo_statuses = ("open", "in_progress", "done")
        if tstat not in valid_todo_statuses:
            return {"ok": False, "error": f"Invalid todo_status '{tstat}'. Must be one of: {', '.join(valid_todo_statuses)}"}, None
        sets.append(sql.SQL("todo_status = %s"))
        params.append(tstat)
    for k, col in [("title", "title"), ("assigned_to", "assigned_to"), ("notes", "description")]:
        if args.get(k) is not None:
            sets.append(sql.SQL("{} = %s").format(sql.Identifier(col)))
            params.append(str(args[k]).strip())
    if args.get("due_date"):
        sets.append(sql.SQL("target_date = %s"))
        params.append(date.fromisoformat(str(args["due_date"]).strip()))
    if not sets:
        return {"ok": False, "error": "No fields provided to update"}, None
    params.append(tid)
    row = conn.execute(
        sql.SQL("UPDATE agenda_items SET {} WHERE id = %s AND agenda_id IS NULL RETURNING id, title, todo_status").format(
            sql.SQL(", ").join(sets)
        ),
        tuple(params),
    ).fetchone()
    if not row:
        return {"ok": False, "error": f"Backlog todo #{tid} not found"}, None
    return (
        {"ok": True, "todo_id": row[0], "title": row[1], "todo_status": row[2]},
        {"tool": name, "summary": f"Updated todo '{row[1]}' ({row[2]})", "route": "/app/backlog"},
    )


def _list_council_submissions(call: ToolCall) -> ToolResult:
    conn, args, user = call.conn, call.args, call.user
    from ..auth import has_permission
    lim = max(1, min(int(args.get("limit") or 12), 25))
    st = str(args.get("status") or "").strip().lower()
    is_mgr = has_permission(user, "agendas.manage")
    clauses: list[sql.Composable] = []
    params: list = []
    if not is_mgr:
        clauses.append(sql.SQL("submitted_by = %s"))
        params.append(user["id"])
    if st:
        clauses.append(sql.SQL("status = %s"))
        params.append(st)
    where_sql = (sql.SQL("WHERE ") + sql.SQL(" AND ").join(clauses) + sql.SQL(" ")) if clauses else sql.SQL("")
    params.append(lim)
    rows = conn.execute(
        sql.SQL(
            "SELECT id, title, section, submitted_username, status, target_date, description "
            "FROM council_submissions {}ORDER BY id DESC LIMIT %s"
        ).format(where_sql),
        tuple(params),
    ).fetchall()
    return (
        {"ok": True, "submissions": [{"id": r[0], "title": r[1], "section": r[2], "submitted_by": r[3], "status": r[4], "target_date": r[5].isoformat() if r[5] else None, "description": (r[6] or "")[:500]} for r in rows]},
        None,
    )


def _propose_agenda_item(call: ToolCall) -> ToolResult:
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
    existing = conn.execute(
        "SELECT id FROM council_submissions "
        "WHERE submitted_by = %s AND status = 'pending' AND LOWER(title) = LOWER(%s) "
        "ORDER BY id DESC LIMIT 1",
        (user["id"], title),
    ).fetchone()
    if existing:
        return {
            "ok": False,
            "error": f"You already have a pending proposal titled '{title}' (submission_id={existing[0]}). Use update_council_submission to change it.",
        }, None
    from ..auth import db_user_id
    actor_uid = db_user_id(user)
    row = conn.execute(
        "INSERT INTO council_submissions "
        "(submitted_by, submitted_username, title, description, section, recommended_motion, fiscal_impact, target_date, target_note, status) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'pending') RETURNING id",
        (actor_uid, username, title, desc, sec, motion, fiscal, tdate, tnote),
    ).fetchone()
    return (
        {"ok": True, "submission_id": row[0], "title": title, "status": "pending"},
        {"tool": name, "summary": f"Submitted agenda proposal '{title}'", "route": "/app/council"},
    )


def _update_council_submission(call: ToolCall) -> ToolResult:
    conn, name, args, user = call.conn, call.name, call.args, call.user
    sid = int(args["submission_id"])
    sub = conn.execute(
        "SELECT id, submitted_by, status, title FROM council_submissions WHERE id = %s FOR UPDATE",
        (sid,),
    ).fetchone()
    if not sub:
        return {"ok": False, "error": f"Submission #{sid} not found"}, None
    if not ("agendas.manage" in (user.get("permissions") or []) or "*" in (user.get("permissions") or []) or user.get("role") == "admin") and sub[1] != user.get("id"):
        return {"ok": False, "error": "You may only edit your own submissions"}, None
    if sub[2] != "pending":
        return {"ok": False, "error": "Only pending submissions can be edited"}, None
    sets: list[sql.Composable] = []
    vals: list = []
    for col in ("title", "description", "section", "recommended_motion", "fiscal_impact", "target_note"):
        if args.get(col) is not None:
            val = str(args[col]).strip()
            if col == "title" and not val:
                return {"ok": False, "error": "Proposal title cannot be empty"}, None
            sets.append(sql.SQL("{} = %s").format(sql.Identifier(col)))
            vals.append(val)
    if args.get("target_date") is not None:
        raw_td = str(args["target_date"]).strip()
        sets.append(sql.SQL("target_date = %s"))
        vals.append(date.fromisoformat(raw_td) if raw_td else None)
    if not sets:
        return {"ok": False, "error": "No fields provided to update"}, None
    vals.append(sid)
    conn.execute(
        sql.SQL("UPDATE council_submissions SET {} WHERE id = %s").format(sql.SQL(", ").join(sets)),
        tuple(vals),
    )
    new_title = str(args.get("title") or sub[3]).strip()
    return (
        {"ok": True, "submission_id": sid, "title": new_title, "status": "pending"},
        {"tool": name, "summary": f"Updated agenda proposal '{new_title}'", "route": "/app/council"},
    )


def _archive_item_to_records(call: ToolCall) -> ToolResult:
    conn, name, args, user, username = call.conn, call.name, call.args, call.user, call.username
    from ..auth import has_permission, is_demo_mode
    from ..registry import is_module_enabled
    if is_demo_mode():
        return {"ok": False, "error": "Archiving agenda items is disabled in demo mode"}, None
    if not is_module_enabled("records"):
        return {"ok": False, "error": "The 'records' module is currently disabled."}, None
    if not has_permission(user, "records.manage"):
        return {"ok": False, "error": "Insufficient permissions: records.manage required"}, None
    ag_id, item_id = int(args["agenda_id"]), int(args["item_id"])
    cat = str(args.get("category") or "Resolution").strip()
    is_public = bool(args["is_public"]) if args.get("is_public") is not None else False
    it = conn.execute(
        "SELECT i.title, i.description, a.finalized_at, a.status "
        "FROM agenda_items i JOIN agendas a ON a.id = i.agenda_id "
        "WHERE i.id = %s AND i.agenda_id = %s",
        (item_id, ag_id),
    ).fetchone()
    if not it:
        return {"ok": False, "error": f"Item #{item_id} not found on agenda #{ag_id}"}, None
    is_finalized = bool(it[2] is not None or str(it[3] or "").lower().startswith("finalized"))
    if is_public and not is_finalized:
        return {"ok": False, "error": "Cannot publish an unfinalized draft agenda item publicly; finalize the agenda first or set is_public=false."}, None
    import secrets
    year = city_today(conn).year
    tmp_doc_num = f"REC-{year}-TMP-{secrets.token_hex(4).upper()}"
    row = conn.execute(
        "INSERT INTO repository_documents (doc_number, category, title, notes, is_public, created_by) VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
        (tmp_doc_num, cat, it[0], it[1] or "", is_public, username),
    ).fetchone()
    dnum = f"REC-{year}-{row[0]:04d}"
    conn.execute("UPDATE repository_documents SET doc_number = %s WHERE id = %s", (dnum, row[0]))
    return (
        {"ok": True, "doc_id": row[0], "doc_number": dnum, "title": it[0], "is_public": is_public},
        {"tool": name, "summary": f"Archived '{it[0]}' to Records ({dnum})", "route": "/app/records-repo"},
    )


def _push_permit_to_agenda(call: ToolCall) -> ToolResult:
    conn, name, args, user = call.conn, call.name, call.args, call.user
    from ..auth import has_permission
    from ..registry import is_module_enabled
    if not is_module_enabled("agendas"):
        return {"ok": False, "error": "The 'agendas' module is currently disabled."}, None
    if not has_permission(user, "agendas.manage"):
        return {"ok": False, "error": "Insufficient permissions: agendas.manage required"}, None
    pnum, ag_id = str(args["permit_number"]).strip(), int(args["agenda_id"])
    sec = str(args.get("section_name") or "New Business").strip() or "New Business"
    p = conn.execute("SELECT id, permit_type_name, property_address, applicant_name FROM permits WHERE permit_number = %s", (pnum,)).fetchone()
    if not p:
        return {"ok": False, "error": f"Permit {pnum} not found"}, None
    err = _check_agenda_mutable(conn, ag_id, user)
    if err:
        return {"ok": False, "error": err}, None
    next_pos = conn.execute("SELECT COALESCE(MAX(position), 0) + 1 FROM agenda_items WHERE agenda_id = %s", (ag_id,)).fetchone()[0]
    title = f"{pnum}: {p[1]} — {p[2]}"
    desc = f"Applicant: {p[3] or 'N/A'}\nProperty: {p[2] or 'N/A'}"
    it = conn.execute(
        "INSERT INTO agenda_items (agenda_id, position, section, title, description) VALUES (%s, %s, %s, %s, %s) RETURNING id",
        (ag_id, next_pos, sec, title, desc),
    ).fetchone()
    from ..agendas.helpers import _touch_agenda
    _touch_agenda(conn, ag_id)
    return (
        {"ok": True, "item_id": it[0], "agenda_id": ag_id, "permit_number": pnum},
        {"tool": name, "summary": f"Pushed {pnum} onto agenda #{ag_id}", "route": f"/app/agendas/{ag_id}"},
    )


def _list_parcels(call: ToolCall) -> ToolResult:
    conn, args = call.conn, call.args
    lim = max(1, min(int(args.get("limit") or 15), 30))
    q = str(args.get("search") or "").strip()
    if q:
        rows = conn.execute(
            "SELECT id, parcel_id, address, owner_name, zoning_district FROM permit_parcels "
            "WHERE parcel_id ILIKE %s OR address ILIKE %s OR owner_name ILIKE %s ORDER BY id DESC LIMIT %s",
            (f"%{q}%", f"%{q}%", f"%{q}%", lim),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT id, parcel_id, address, owner_name, zoning_district FROM permit_parcels ORDER BY id DESC LIMIT %s",
            (lim,),
        ).fetchall()
    return (
        {"ok": True, "parcels": [{"id": r[0], "parcel_id": r[1], "address": r[2], "owner_name": r[3], "zoning_district": r[4]} for r in rows]},
        None,
    )


def _update_calendar_event(call: ToolCall) -> ToolResult:
    conn, name, args = call.conn, call.name, call.args
    eid = int(args["event_id"])
    sets, params = [], []
    for k in ("title", "start_time", "location", "description"):
        if args.get(k) is not None:
            sets.append(sql.SQL("{} = %s").format(sql.Identifier(k)))
            params.append(str(args[k]).strip())
    if args.get("event_date"):
        sets.append(sql.SQL("event_date = %s"))
        params.append(date.fromisoformat(str(args["event_date"]).strip()))
    if args.get("is_public") is not None:
        sets.append(sql.SQL("is_public = %s"))
        params.append(bool(args["is_public"]))
    if not sets:
        return {"ok": False, "error": "No fields provided"}, None
    params.append(eid)
    row = conn.execute(
        sql.SQL("UPDATE calendar_events SET {} WHERE id = %s RETURNING id, title, event_date").format(
            sql.SQL(", ").join(sets)
        ),
        tuple(params),
    ).fetchone()
    if not row:
        return {"ok": False, "error": f"Calendar event #{eid} not found"}, None
    return (
        {"ok": True, "event_id": row[0], "title": row[1], "event_date": row[2].isoformat()},
        {"tool": name, "summary": f"Updated calendar event '{row[1]}'", "route": "/app/calendar-manage"},
    )


_CIVIC_EXT_TOOLS: dict[str, ToolHandler] = {
    "delete_agenda_item": _delete_agenda_item,
    "merge_agenda_items": _merge_agenda_items,
    "update_todo": _update_todo,
    "list_council_submissions": _list_council_submissions,
    "propose_agenda_item": _propose_agenda_item,
    "update_council_submission": _update_council_submission,
    "archive_item_to_records": _archive_item_to_records,
    "push_permit_to_agenda": _push_permit_to_agenda,
    "list_parcels": _list_parcels,
    "update_calendar_event": _update_calendar_event,
}


def execute_civic_ext_tool(conn, name: str, args: dict, user: dict, username: str) -> tuple[dict, dict | None] | None:
    return dispatch(_CIVIC_EXT_TOOLS, ToolCall(conn, name, args, user, username))
