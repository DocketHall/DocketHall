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

"""Assistant tools for agendas, to-dos and council submissions."""
from __future__ import annotations

from datetime import date
from psycopg import sql
from fastapi import HTTPException

from ..agendas.helpers import require_minutes_editable, require_agenda_not_finalized
from ..auth.roles import has_permission
from .tool_helpers import (
    extract_search_terms,
)
from ..untrusted_text import wrap_untrusted
from ..tool_call import ToolCall, ToolHandler, ToolResult
from .. import agendas as _agendas, audit, db
from ..auth import config as auth_config, roles as auth_roles
from ..agendas import helpers, schema
from ..auth.sessions import db_user_id


def add_agenda_item_attachment_tool(args: dict, user: dict) -> tuple[dict, dict | None]:
    """Attach a text document to an agenda item outside an outer DB connection checkout."""
    if auth_config.is_demo_mode():
        return {"ok": False, "error": "Adding agenda item attachments is disabled in demo mode"}, None

    ag_id = int(args["agenda_id"])
    with db.pool.connection() as conn:
        ag_row = conn.execute("SELECT id, title FROM agendas WHERE id = %s", (ag_id,)).fetchone()
        if not ag_row:
            return {"ok": False, "error": f"Agenda #{ag_id} not found"}, None
        if args.get("item_id") is not None:
            item_id = int(args["item_id"])
            it_row = conn.execute(
                "SELECT id, title FROM agenda_items WHERE id = %s AND agenda_id = %s",
                (item_id, ag_id),
            ).fetchone()
        else:
            it_row = conn.execute(
                "SELECT id, title FROM agenda_items WHERE agenda_id = %s ORDER BY id DESC LIMIT 1",
                (ag_id,),
            ).fetchone()
        if not it_row:
            return {"ok": False, "error": f"No agenda item found on agenda #{ag_id}. Add an agenda item first."}, None
    item_id = it_row["id"]
    doc_title = str(args.get("title") or "").strip() or "Attachment"
    doc_content = str(args.get("content") or "").strip()
    if not doc_content:
        return {"ok": False, "error": "Attachment content cannot be empty"}, None
    _agendas.create_text_document(
        ag_id,
        item_id,
        _agendas.TextDocIn(title=doc_title, content=doc_content),
        user,
    )
    summary = f"Attached '{doc_title}' to '{it_row['title']}' on {ag_row['title']}"
    audit.record_audit(user["username"], "ai.add_agenda_item_attachment", "agenda_items", str(item_id), summary)
    return (
        {"ok": True, "agenda_id": ag_id, "item_id": item_id, "title": doc_title},
        {"tool": "add_agenda_item_attachment", "summary": summary, "route": f"/app/agendas/{ag_id}"},
    )


def _create_agenda(call: ToolCall) -> ToolResult:
    conn, name, args = call.conn, call.name, call.args
    title = str(args.get("title") or "").strip() or "Meeting Agenda"
    body = str(args.get("body") or "City Council").strip() or "City Council"
    mdate = date.fromisoformat(str(args["meeting_date"]).strip())
    mtime = str(args.get("meeting_time") or "6:30 PM").strip()
    cat_row = conn.execute("SELECT categories FROM agenda_preferences WHERE id = 1").fetchone()
    default_status = "In Progress"
    if cat_row and isinstance(cat_row["categories"], list) and cat_row["categories"]:
        first_cat = cat_row["categories"][0]
        if isinstance(first_cat, dict) and first_cat.get("name"):
            default_status = first_cat["name"]
    row = conn.execute(
        "INSERT INTO agendas (title, body, meeting_date, meeting_time, status) "
        "VALUES (%s, %s, %s, %s, %s) RETURNING id, title, body, meeting_date, meeting_time, status",
        (title, body, mdate, mtime, default_status),
    ).fetchone()
    ag_id = row["id"]
    route = f"/app/agendas/{ag_id}"
    return (
        {"ok": True, "agenda_id": ag_id, "title": row["title"], "body": row["body"], "meeting_date": row["meeting_date"].isoformat(), "meeting_time": row["meeting_time"], "status": row["status"]},
        {"tool": name, "summary": f"Created agenda #{ag_id}: {row['title']} ({row['body']}, {row['meeting_date'].isoformat()} at {row['meeting_time']})", "route": route},
    )


def _add_agenda_item(call: ToolCall) -> ToolResult:
    conn, name, args, user = call.conn, call.name, call.args, call.user
    ag_id = int(args["agenda_id"])
    ag_exists = conn.execute(
        "SELECT id, title, status, finalized_at FROM agendas WHERE id = %s",
        (ag_id,),
    ).fetchone()
    if not ag_exists:
        return {"ok": False, "error": f"Agenda #{ag_id} not found"}, None
    cat_row = conn.execute("SELECT categories FROM agenda_preferences WHERE id = 1").fetchone()
    final_cats = {
        c["name"]
        for c in (cat_row["categories"] if cat_row and isinstance(cat_row["categories"], list) else [])
        if isinstance(c, dict) and (c.get("warn_on_leave") or c.get("is_final")) and c.get("name")
    }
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
    sec_match = conn.execute(
        "SELECT section, MAX(position) FROM agenda_items "
        "WHERE agenda_id = %s AND LOWER(trim(section)) = LOWER(trim(%s)) "
        "GROUP BY section ORDER BY MAX(position) DESC LIMIT 1",
        (ag_id, section_name),
    ).fetchone()
    if sec_match:
        section_name = sec_match["section"]
        insert_pos = int(sec_match[1]) + 1
        conn.execute(
            "UPDATE agenda_items SET position = position + 1 WHERE agenda_id = %s AND position >= %s",
            (ag_id, insert_pos),
        )
    else:
        max_pos = conn.execute("SELECT COALESCE(MAX(position), 0) FROM agenda_items WHERE agenda_id = %s", (ag_id,)).fetchone()[0]
        insert_pos = int(max_pos) + 1
    row = conn.execute(
        "INSERT INTO agenda_items (agenda_id, position, title, section, description) "
        "VALUES (%s, %s, %s, %s, %s) RETURNING id",
        (ag_id, insert_pos, title, section_name, desc),
    ).fetchone()
    helpers.touch_agenda(conn, ag_id)
    return (
        {"ok": True, "item_id": row["id"], "agenda_id": ag_id, "title": title, "section_name": section_name},
        {"tool": name, "summary": f"Added item '{title}' to {ag_exists['title']}", "route": f"/app/agendas/{ag_id}"},
    )


def _update_agenda_item(call: ToolCall) -> ToolResult:
    conn, name, args, user = call.conn, call.name, call.args, call.user
    ag_id = int(args["agenda_id"])
    item_id = int(args["item_id"])
    ag_exists = conn.execute(
        "SELECT id, title, status, finalized_at FROM agendas WHERE id = %s",
        (ag_id,),
    ).fetchone()
    if not ag_exists:
        return {"ok": False, "error": f"Agenda #{ag_id} not found"}, None
    cat_row = conn.execute("SELECT categories FROM agenda_preferences WHERE id = 1").fetchone()
    final_cats = {
        c["name"]
        for c in (cat_row["categories"] if cat_row and isinstance(cat_row["categories"], list) else [])
        if isinstance(c, dict) and (c.get("warn_on_leave") or c.get("is_final")) and c.get("name")
    }
    ag_status = str(ag_exists["status"] or "")
    if ag_exists["finalized_at"] is not None or ag_status.lower().startswith("finalized") or ag_status in final_cats:
        return {
            "ok": False,
            "error": f"Agenda #{ag_id} ('{ag_exists['title']}') is finalized and cannot be modified.",
        }, None
    require_minutes_editable(conn, ag_id, user)
    it_row = conn.execute(
        "SELECT id, title FROM agenda_items WHERE id = %s AND agenda_id = %s",
        (item_id, ag_id),
    ).fetchone()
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
    sets: list[sql.Composable] = []
    params = []
    for arg_k, db_col in col_map.items():
        if args.get(arg_k) is not None:
            sets.append(sql.SQL("{} = %s").format(sql.Identifier(db_col)))
            params.append(str(args[arg_k]).strip())
    if not sets:
        return {"ok": False, "error": "No fields provided to update"}, None
    params.extend([item_id, ag_id])
    conn.execute(
        sql.SQL("UPDATE agenda_items SET {} WHERE id = %s AND agenda_id = %s").format(
            sql.SQL(", ").join(sets)
        ),
        tuple(params),
    )
    helpers.touch_agenda(conn, ag_id)
    new_title = str(args.get("title") or it_row["title"]).strip()
    return (
        {"ok": True, "item_id": item_id, "agenda_id": ag_id, "title": new_title},
        {"tool": name, "summary": f"Updated item #{item_id} ('{new_title}') on {ag_exists['title']}", "route": f"/app/agendas/{ag_id}"},
    )


def _create_todo(call: ToolCall) -> ToolResult:
    conn, name, args, username = call.conn, call.name, call.args, call.username
    title = str(args.get("title") or "").strip()
    due_raw = str(args.get("due_date") or "").strip()
    due_val = date.fromisoformat(due_raw) if due_raw else None
    notes = str(args.get("notes") or "").strip()
    next_pos = conn.execute(
        "SELECT COALESCE(MAX(position), 0) + 1 FROM agenda_items WHERE agenda_id IS NULL"
    ).fetchone()[0]
    row = conn.execute(
        "INSERT INTO agenda_items (agenda_id, position, title, description, target_date, todo_status, assigned_to, recurrence) "
        "VALUES (NULL, %s, %s, %s, %s, 'open', %s, 'none') RETURNING id",
        (next_pos, title, notes, due_val, username),
    ).fetchone()
    return (
        {"ok": True, "todo_id": row["id"], "title": title, "due_date": due_val.isoformat() if due_val else None},
        {"tool": name, "summary": f"Added backlog todo: {title}", "route": "/app/backlog"},
    )


def _list_agendas(call: ToolCall) -> ToolResult:
    conn, args, user = call.conn, call.args, call.user
    lim = max(1, min(int(args.get("limit") or 8), 20))
    where_sql = sql.SQL("") if has_permission(user, "agendas.manage") else sql.SQL("WHERE (finalized_at IS NOT NULL OR STARTS_WITH(LOWER(status), 'finalized')) ")
    rows = conn.execute(
        sql.SQL("SELECT id, title, body, meeting_date, meeting_time, status FROM agendas {}ORDER BY meeting_date DESC NULLS LAST, id DESC LIMIT %s").format(where_sql),
        (lim,),
    ).fetchall()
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


def _search_agendas(call: ToolCall) -> ToolResult:
    conn, args, user = call.conn, call.args, call.user
    q = str(args.get("query") or "").strip()
    lim = max(1, min(int(args.get("limit") or 6), 15))
    if not q:
        return ({"ok": False, "error": "query is required"}, None)
    can_see_drafts = has_permission(user, "agendas.manage")
    vis_clause = sql.SQL("TRUE") if can_see_drafts else sql.SQL("(a.finalized_at IS NOT NULL OR STARTS_WITH(LOWER(a.status), 'finalized'))")
    min_vis_clause = sql.SQL("TRUE") if can_see_drafts else sql.SQL("COALESCE(a.minutes_status, 'draft') = 'approved'")
    terms = extract_search_terms(q) or [q]
    like_q = f"%{q}%"
    term_likes = [f"%{t}%" for t in terms]
    term_conds_a = sql.SQL(" AND ").join(
        sql.SQL(
            "(a.title ILIKE %s OR a.body ILIKE %s OR a.uploaded_packet_text ILIKE %s "
            "OR ({} AND a.uploaded_minutes_text ILIKE %s))"
        ).format(min_vis_clause)
        for _ in term_likes
    )
    term_params_a = [p for lk in term_likes for p in (lk, lk, lk, lk)]
    term_conds_ai = sql.SQL(" AND ").join(
        sql.SQL(
            "(ai.title ILIKE %s OR ai.description ILIKE %s OR ai.recommended_motion ILIKE %s "
            "OR ({} AND ai.minutes_notes ILIKE %s))"
        ).format(min_vis_clause)
        for _ in term_likes
    )
    term_params_ai = [p for lk in term_likes for p in (lk, lk, lk, lk)]
    rows = conn.execute(
        sql.SQL(
            "SELECT a.id, a.title, a.body, a.meeting_date, a.status, "
            "  a.uploaded_packet_name, "
            "  CASE WHEN {} THEN a.uploaded_minutes_name ELSE '' END AS uploaded_minutes_name, "
            "  CASE WHEN a.uploaded_packet_text != '' THEN "
            "    ts_headline('english', a.uploaded_packet_text, websearch_to_tsquery('english', %s), "
            "                'MaxWords=45, MinWords=15, StartSel=**, StopSel=**, MaxFragments=2, FragmentDelimiter= ... ') "
            "  ELSE '' END AS packet_snip, "
            "  CASE WHEN {} AND a.uploaded_minutes_text != '' THEN "
            "    ts_headline('english', a.uploaded_minutes_text, websearch_to_tsquery('english', %s), "
            "                'MaxWords=45, MinWords=15, StartSel=**, StopSel=**, MaxFragments=2, FragmentDelimiter= ... ') "
            "  ELSE '' END AS minutes_snip, "
            "  a.uploaded_packet_text, "
            "  CASE WHEN {} THEN a.uploaded_minutes_text ELSE '' END AS uploaded_minutes_text "
            "FROM agendas a "
            "WHERE {} AND ( "
            "  a.title ILIKE %s OR a.body ILIKE %s "
            "  OR to_tsvector('english', coalesce(a.title, '') || ' ' || coalesce(a.body, '') || ' ' || coalesce(a.uploaded_packet_text, '') || ' ' || (CASE WHEN {} THEN coalesce(a.uploaded_minutes_text, '') ELSE '' END)) @@ websearch_to_tsquery('english', %s) "
            "  OR ({}) "
            "  OR EXISTS (SELECT 1 FROM agenda_items ai WHERE ai.agenda_id = a.id AND ({})) "
            ") "
            "ORDER BY a.meeting_date DESC NULLS LAST, a.id DESC LIMIT %s"
        ).format(min_vis_clause, min_vis_clause, min_vis_clause, vis_clause, min_vis_clause, term_conds_a, term_conds_ai),
        (q, q, like_q, like_q, q, *term_params_a, *term_params_ai, lim),
    ).fetchall()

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
        ag_id = r["id"]
        item_rows = conn.execute(
            sql.SQL(
                "SELECT ai.title, ai.section, ai.description FROM agenda_items ai "
                "JOIN agendas a ON a.id = ai.agenda_id "
                "WHERE ai.agenda_id = %s AND ({}) "
                "ORDER BY ai.position ASC, ai.id ASC LIMIT 4"
            ).format(term_conds_ai),
            (ag_id, *term_params_ai),
        ).fetchall()
        p_snip = " ".join((r["packet_snip"] or "").split()) or _fallback_excerpt(r["uploaded_packet_text"] or "")
        m_snip = " ".join((r["minutes_snip"] or "").split()) or _fallback_excerpt(r["uploaded_minutes_text"] or "")
        agendas_out.append({
            "id": ag_id,
            "title": r["title"],
            "body": r["body"],
            "meeting_date": r["meeting_date"].isoformat() if r["meeting_date"] else None,
            "status": r["status"],
            "uploaded_packet_name": wrap_untrusted(r["uploaded_packet_name"]),
            "uploaded_minutes_name": wrap_untrusted(r["uploaded_minutes_name"]),
            "packet_excerpt": wrap_untrusted(p_snip[:600]) if p_snip else "",
            "minutes_excerpt": wrap_untrusted(m_snip[:600]) if m_snip else "",
            "matched_items": [
                {"title": ir["title"], "section": ir["section"], "description": (ir["description"] or "")[:200]}
                for ir in item_rows
            ],
        })
    return ({"ok": True, "agendas": agendas_out}, None)


def _get_agenda_details(call: ToolCall) -> ToolResult:
    conn, args, user = call.conn, call.args, call.user
    ag_id = int(args["agenda_id"])
    fin_and = "" if has_permission(user, "agendas.manage") else " AND (finalized_at IS NOT NULL OR STARTS_WITH(LOWER(status), 'finalized'))"
    ag = conn.execute(
        "SELECT id, title, body, meeting_date, meeting_time, status, finalized_at, minutes_status "
        f"FROM agendas WHERE id = %s{fin_and}",
        (ag_id,),
    ).fetchone()
    if not ag:
        return {"ok": False, "error": f"Agenda #{ag_id} not found"}, None
    items = conn.execute(
        "SELECT id, position, section, title, description, presenter, recommended_motion "
        "FROM agenda_items WHERE agenda_id = %s ORDER BY position, id",
        (ag_id,),
    ).fetchall()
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
                    {"id": it["id"], "position": it["position"], "section": it["section"], "title": it["title"], "description": (it["description"] or "")[:300], "presenter": it["presenter"], "recommended_motion": it["recommended_motion"]}
                    for it in items
                ],
            },
        },
        None,
    )


def _list_backlog_todos(call: ToolCall) -> ToolResult:
    conn, args = call.conn, call.args
    q = str(args.get("query") or "").strip()
    st_f = str(args.get("status") or "").strip().lower()
    like = f"%{q}%"
    rows = conn.execute(
        "SELECT id, title, description, target_body, target_date, todo_status, assigned_to "
        "FROM agenda_items WHERE agenda_id IS NULL "
        "AND (%s = '' OR title ILIKE %s OR description ILIKE %s) "
        "AND (%s = '' OR LOWER(todo_status) = %s) ORDER BY id DESC LIMIT 20",
        (q, like, like, st_f, st_f),
    ).fetchall()
    return (
        {
            "ok": True,
            "todos": [
                {
                    "id": r["id"],
                    "title": r["title"],
                    "description": (r["description"] or "")[:250],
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


def check_agenda_mutable(conn, agenda_id: int, user: dict) -> str | None:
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
        keys = [
            r["object_key"]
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
        helpers.renumber_items(conn, ag_id)
        helpers.touch_agenda(conn, ag_id)
        if keys:
            still_referenced = {
                r["object_key"]
                for r in conn.execute(
                    "SELECT object_key FROM agenda_documents WHERE object_key = ANY(%s)",
                    (keys,),
                ).fetchall()
            }
            keys = [k for k in keys if k not in still_referenced]
        audit.record_audit(
            user["username"],
            "agenda.item_deleted",
            "agenda_items",
            str(item_id),
            f"Deleted item '{row['title']}' from agenda #{ag_id} via AI assistant",
            conn=conn,
        )
    if keys:
        schema.remove_storage_objects(keys)
    return (
        {"ok": True, "agenda_id": ag_id, "deleted_item_id": item_id},
        {"tool": "delete_agenda_item", "summary": f"Deleted item '{row['title']}' from agenda #{ag_id}", "route": f"/app/agendas/{ag_id}"},
    )


def _delete_agenda_item(call: ToolCall) -> ToolResult:
    args, user = call.args, call.user
    return delete_agenda_item_tool(args, user)


def _merge_agenda_items(call: ToolCall) -> ToolResult:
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
    helpers.renumber_items(conn, ag_id)
    helpers.touch_agenda(conn, ag_id)
    return (
        {"ok": True, "agenda_id": ag_id, "kept_item_id": keep_id, "removed_item_id": rem_id, "title": new_title},
        {"tool": name, "summary": f"Merged '{rem_row['title']}' into '{new_title}' on agenda #{ag_id}", "route": f"/app/agendas/{ag_id}"},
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
        {"ok": True, "todo_id": row["id"], "title": row["title"], "todo_status": row["todo_status"]},
        {"tool": name, "summary": f"Updated todo '{row['title']}' ({row['todo_status']})", "route": "/app/backlog"},
    )


def _list_council_submissions(call: ToolCall) -> ToolResult:
    conn, args, user = call.conn, call.args, call.user
    lim = max(1, min(int(args.get("limit") or 12), 25))
    st = str(args.get("status") or "").strip().lower()
    is_mgr = auth_roles.has_permission(user, "agendas.manage")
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
        {"ok": True, "submissions": [{"id": r["id"], "title": r["title"], "section": r["section"], "submitted_by": r["submitted_username"], "status": r["status"], "target_date": r["target_date"].isoformat() if r["target_date"] else None, "description": (r["description"] or "")[:500]} for r in rows]},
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
            "error": f"You already have a pending proposal titled '{title}' (submission_id={existing['id']}). Use update_council_submission to change it.",
        }, None
    actor_uid = db_user_id(user)
    row = conn.execute(
        "INSERT INTO council_submissions "
        "(submitted_by, submitted_username, title, description, section, recommended_motion, fiscal_impact, target_date, target_note, status) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'pending') RETURNING id",
        (actor_uid, username, title, desc, sec, motion, fiscal, tdate, tnote),
    ).fetchone()
    return (
        {"ok": True, "submission_id": row["id"], "title": title, "status": "pending"},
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
    if not ("agendas.manage" in (user.get("permissions") or []) or "*" in (user.get("permissions") or []) or user.get("role") == "admin") and sub["submitted_by"] != user.get("id"):
        return {"ok": False, "error": "You may only edit your own submissions"}, None
    if sub["status"] != "pending":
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
    new_title = str(args.get("title") or sub["title"]).strip()
    return (
        {"ok": True, "submission_id": sid, "title": new_title, "status": "pending"},
        {"tool": name, "summary": f"Updated agenda proposal '{new_title}'", "route": "/app/council"},
    )


TOOLS: dict[str, ToolHandler] = {
    "create_agenda": _create_agenda,
    "add_agenda_item": _add_agenda_item,
    "update_agenda_item": _update_agenda_item,
    "create_todo": _create_todo,
    "list_agendas": _list_agendas,
    "search_agendas": _search_agendas,
    "get_agenda_details": _get_agenda_details,
    "list_backlog_todos": _list_backlog_todos,
    "delete_agenda_item": _delete_agenda_item,
    "merge_agenda_items": _merge_agenda_items,
    "update_todo": _update_todo,
    "list_council_submissions": _list_council_submissions,
    "propose_agenda_item": _propose_agenda_item,
    "update_council_submission": _update_council_submission,
}
