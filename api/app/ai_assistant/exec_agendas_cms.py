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

"""AI Assistant tool execution handlers."""
from __future__ import annotations

from datetime import date

from psycopg import sql

from ..auth import has_permission
from .declarations import *  # noqa: F401,F403
from .tool_helpers import *  # noqa: F401,F403
from .tool_helpers import _wrap_untrusted


def add_agenda_item_attachment_tool(args: dict, user: dict) -> tuple[dict, dict | None]:
    """Attach a text document to an agenda item outside an outer DB connection checkout."""
    from ..auth import is_demo_mode
    from ..audit import record_audit
    from ..db import pool
    if is_demo_mode():
        return {"ok": False, "error": "Adding agenda item attachments is disabled in demo mode"}, None
    from .. import agendas as _agendas

    ag_id = int(args["agenda_id"])
    with pool.connection() as conn:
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
    item_id = it_row[0]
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
    summary = f"Attached '{doc_title}' to '{it_row[1]}' on {ag_row[1]}"
    record_audit(user["username"], "ai.add_agenda_item_attachment", "agenda_items", str(item_id), summary)
    return (
        {"ok": True, "agenda_id": ag_id, "item_id": item_id, "title": doc_title},
        {"tool": "add_agenda_item_attachment", "summary": summary, "route": f"/app/agendas/{ag_id}"},
    )


def execute_agendas_cms_tool(conn, name: str, args: dict, user: dict, username: str) -> tuple[dict, dict | None] | None:
    if name == "create_agenda":
        title = str(args.get("title") or "").strip() or "Meeting Agenda"
        body = str(args.get("body") or "City Council").strip() or "City Council"
        mdate = date.fromisoformat(str(args["meeting_date"]).strip())
        mtime = str(args.get("meeting_time") or "6:30 PM").strip()
        cat_row = conn.execute("SELECT categories FROM agenda_preferences WHERE id = 1").fetchone()
        default_status = "In Progress"
        if cat_row and isinstance(cat_row[0], list) and cat_row[0]:
            first_cat = cat_row[0][0]
            if isinstance(first_cat, dict) and first_cat.get("name"):
                default_status = first_cat["name"]
        row = conn.execute(
            "INSERT INTO agendas (title, body, meeting_date, meeting_time, status) "
            "VALUES (%s, %s, %s, %s, %s) RETURNING id, title, body, meeting_date, meeting_time, status",
            (title, body, mdate, mtime, default_status),
        ).fetchone()
        ag_id = row[0]
        route = f"/app/agendas/{ag_id}"
        return (
            {"ok": True, "agenda_id": ag_id, "title": row[1], "body": row[2], "meeting_date": row[3].isoformat(), "meeting_time": row[4], "status": row[5]},
            {"tool": name, "summary": f"Created agenda #{ag_id}: {row[1]} ({row[2]}, {row[3].isoformat()} at {row[4]})", "route": route},
        )

    if name == "add_agenda_item":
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
            for c in (cat_row[0] if cat_row and isinstance(cat_row[0], list) else [])
            if isinstance(c, dict) and (c.get("warn_on_leave") or c.get("is_final")) and c.get("name")
        }
        ag_status = str(ag_exists[2] or "")
        if ag_exists[3] is not None or ag_status.lower().startswith("finalized") or ag_status in final_cats:
            return {
                "ok": False,
                "error": f"Agenda #{ag_id} ('{ag_exists[1]}') is finalized and cannot be modified.",
            }, None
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
            section_name = sec_match[0]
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
        return (
            {"ok": True, "item_id": row[0], "agenda_id": ag_id, "title": title, "section_name": section_name},
            {"tool": name, "summary": f"Added item '{title}' to {ag_exists[1]}", "route": f"/app/agendas/{ag_id}"},
        )

    if name == "update_agenda_item":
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
            for c in (cat_row[0] if cat_row and isinstance(cat_row[0], list) else [])
            if isinstance(c, dict) and (c.get("warn_on_leave") or c.get("is_final")) and c.get("name")
        }
        ag_status = str(ag_exists[2] or "")
        if ag_exists[3] is not None or ag_status.lower().startswith("finalized") or ag_status in final_cats:
            return {
                "ok": False,
                "error": f"Agenda #{ag_id} ('{ag_exists[1]}') is finalized and cannot be modified.",
            }, None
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
        new_title = str(args.get("title") or it_row[1]).strip()
        return (
            {"ok": True, "item_id": item_id, "agenda_id": ag_id, "title": new_title},
            {"tool": name, "summary": f"Updated item #{item_id} ('{new_title}') on {ag_exists[1]}", "route": f"/app/agendas/{ag_id}"},
        )

    if name == "add_agenda_item_attachment":
        from ..auth import is_demo_mode
        if is_demo_mode():
            return {"ok": False, "error": "Adding agenda item attachments is disabled in demo mode"}, None
        from .. import agendas as _agendas

        ag_id = int(args["agenda_id"])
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
        item_id = it_row[0]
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
        return (
            {"ok": True, "agenda_id": ag_id, "item_id": item_id, "title": doc_title},
            {"tool": name, "summary": f"Attached '{doc_title}' to '{it_row[1]}' on {ag_row[1]}", "route": f"/app/agendas/{ag_id}"},
        )

    if name == "create_todo":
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
            {"ok": True, "todo_id": row[0], "title": title, "due_date": due_val.isoformat() if due_val else None},
            {"tool": name, "summary": f"Added backlog todo: {title}", "route": "/app/backlog"},
        )

    if name == "create_notice":
        title = str(args.get("title") or "").strip()
        raw_cat = str(args.get("category") or "notice").strip().lower()
        cat_map = {"notice": "notice", "news": "news", "bid": "bid", "bid / rfp": "bid", "rfp": "bid", "job": "job", "job posting": "job"}
        cat = cat_map.get(raw_cat, "notice")
        summary = str(args.get("summary") or "").strip()
        body_txt = str(args.get("body") or summary or title).strip()
        is_pub = bool(args.get("is_public", True))
        existing = conn.execute(
            "SELECT id, is_published FROM city_notices WHERE LOWER(trim(title)) = LOWER(%s) ORDER BY id DESC LIMIT 1",
            (title,),
        ).fetchone()
        if existing:
            if not existing[1] and is_pub:
                conn.execute(
                    "UPDATE city_notices SET category = %s, "
                    "summary = COALESCE(NULLIF(%s, ''), summary), "
                    "body = COALESCE(NULLIF(%s, ''), body), "
                    "is_published = TRUE, updated_at = now() WHERE id = %s",
                    (cat, summary, body_txt, existing[0]),
                )
                return (
                    {"ok": True, "notice_id": existing[0], "title": title, "category": cat, "is_published": True, "updated_existing": True},
                    {"tool": name, "summary": f"Published existing notice: {title}", "route": "/app/notices-manage"},
                )
            return (
                {"ok": False, "error": f"A notice titled '{title}' already exists (notice_id={existing[0]}). Use update_notice to modify or publish/unpublish it."},
                None,
            )
        row = conn.execute(
            "INSERT INTO city_notices (title, category, summary, body, is_published, created_by) "
            "VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
            (title, cat, summary, body_txt, is_pub, username),
        ).fetchone()
        return (
            {"ok": True, "notice_id": row[0], "title": title, "category": cat, "is_published": is_pub},
            {"tool": name, "summary": f"Created {cat}: {title}", "route": "/app/notices-manage"},
        )

    if name == "list_notices":
        lim = max(1, min(int(args.get("limit") or 10), 25))
        q = str(args.get("search") or "").strip()
        st = str(args.get("status") or "all").strip().lower()
        clauses = [sql.SQL("1=1")]
        params: list = []
        if not has_permission(user, "notices.manage"):
            clauses.append(
                sql.SQL(
                    "is_published = TRUE AND publish_at <= now() "
                    "AND (expires_at IS NULL OR expires_at >= CURRENT_DATE)"
                )
            )
        elif st == "draft":
            clauses.append(sql.SQL("is_published = FALSE"))
        elif st == "published":
            clauses.append(sql.SQL("is_published = TRUE"))
        if q:
            clauses.append(sql.SQL("(title ILIKE %s OR summary ILIKE %s)"))
            params.extend([f"%{q}%", f"%{q}%"])
        params.append(lim)
        rows = conn.execute(
            sql.SQL(
                "SELECT id, title, category, summary, is_published, publish_at "
                "FROM city_notices WHERE {} ORDER BY id DESC LIMIT %s"
            ).format(sql.SQL(" AND ").join(clauses)),
            tuple(params),
        ).fetchall()
        return (
            {
                "ok": True,
                "notices": [
                    {
                        "id": r[0],
                        "title": r[1],
                        "category": r[2],
                        "summary": r[3],
                        "is_published": r[4],
                        "publish_at": r[5].isoformat() if r[5] else None,
                    }
                    for r in rows
                ],
            },
            None,
        )

    if name == "update_notice":
        target = _find_cms_record(conn, "city_notices", args.get("notice_id"), str(args.get("title_match") or args.get("title") or ""), has_slug=False)
        if not target:
            return ({"ok": False, "error": "Notice not found. Use list_notices to find the notice ID or exact title."}, None)
        nid, current_title = target
        sets = [sql.SQL("updated_at = now()")]
        params_u: list = []
        if args.get("title"):
            sets.append(sql.SQL("title = %s"))
            params_u.append(str(args["title"]).strip())
        if args.get("category"):
            raw_cat = str(args["category"]).strip().lower()
            cat_map = {"notice": "notice", "news": "news", "bid": "bid", "bid / rfp": "bid", "rfp": "bid", "job": "job", "job posting": "job"}
            sets.append(sql.SQL("category = %s"))
            params_u.append(cat_map.get(raw_cat, "notice"))
        if "summary" in args and args["summary"] is not None:
            sets.append(sql.SQL("summary = %s"))
            params_u.append(str(args["summary"]).strip())
        if args.get("body"):
            sets.append(sql.SQL("body = %s"))
            params_u.append(str(args["body"]).strip())
        if "is_public" in args and args["is_public"] is not None:
            sets.append(sql.SQL("is_published = %s"))
            params_u.append(bool(args["is_public"]))
        params_u.append(nid)
        row = conn.execute(
            sql.SQL("UPDATE city_notices SET {} WHERE id = %s RETURNING id, title, is_published").format(
                sql.SQL(", ").join(sets)
            ),
            tuple(params_u),
        ).fetchone()
        return (
            {"ok": True, "notice_id": row[0], "title": row[1], "is_published": row[2]},
            {"tool": name, "summary": f"Updated notice '{row[1]}' ({'published' if row[2] else 'draft'})", "route": "/app/notices-manage"},
        )

    if name == "create_blog_post":
        title = str(args.get("title") or "").strip()
        summary = str(args.get("summary") or "").strip()
        body_txt = str(args.get("body") or "").strip()
        is_pub = bool(args.get("is_published", False))
        slug = _slugify(title, "post")
        existing = conn.execute(
            "SELECT id, is_published, slug FROM blog_posts WHERE slug = %s OR LOWER(trim(title)) = LOWER(%s) ORDER BY id DESC LIMIT 1",
            (slug, title),
        ).fetchone()
        if existing:
            if not existing[1] and is_pub:
                conn.execute(
                    "UPDATE blog_posts SET "
                    "lead_in = COALESCE(NULLIF(%s, ''), lead_in), "
                    "body = COALESCE(NULLIF(%s, ''), body), "
                    "is_published = TRUE, updated_at = now() WHERE id = %s",
                    (summary, _format_blog_body(body_txt), existing[0]),
                )
                return (
                    {"ok": True, "post_id": existing[0], "slug": existing[2], "title": title, "is_published": True, "updated_existing": True},
                    {"tool": name, "summary": f"Published existing blog post: {title}", "route": "/app/blog-manage"},
                )
            return (
                {"ok": False, "error": f"A blog post titled '{title}' already exists (post_id={existing[0]}, slug={existing[2]}). Use update_blog_post to modify or publish/unpublish it."},
                None,
            )
        cat_row = conn.execute("SELECT id FROM blog_categories ORDER BY id ASC LIMIT 1").fetchone()
        if not cat_row:
            cat_row = conn.execute(
                "INSERT INTO blog_categories (name, slug) VALUES ('City News', 'city-news') RETURNING id"
            ).fetchone()
        row = conn.execute(
            "INSERT INTO blog_posts (category_id, slug, title, lead_in, body, is_published, author_name) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id, slug",
            (cat_row[0], slug, title, summary, _format_blog_body(body_txt), is_pub, username),
        ).fetchone()
        return (
            {"ok": True, "post_id": row[0], "slug": row[1], "title": title, "is_published": is_pub},
            {"tool": name, "summary": f"Created blog post ({'published' if is_pub else 'draft'}): {title}", "route": "/app/blog-manage"},
        )

    if name == "list_blog_posts":
        lim = max(1, min(int(args.get("limit") or 10), 25))
        q = str(args.get("search") or "").strip()
        st = str(args.get("status") or "all").strip().lower()
        clauses = ["1=1"]
        params_b: list = []
        clauses_b: list[sql.Composable] = [sql.SQL("1=1")]
        if not has_permission(user, "blog.manage"):
            clauses_b.append(
                sql.SQL(
                    "is_published = TRUE AND publish_at <= now() "
                    "AND (expires_at IS NULL OR expires_at >= CURRENT_DATE) "
                    "AND category_id IN (SELECT id FROM blog_categories WHERE is_public = TRUE)"
                )
            )
        elif st == "draft":
            clauses_b.append(sql.SQL("is_published = FALSE"))
        elif st == "published":
            clauses_b.append(sql.SQL("is_published = TRUE"))
        if q:
            clauses_b.append(sql.SQL("(title ILIKE %s OR lead_in ILIKE %s OR slug ILIKE %s)"))
            params_b.extend([f"%{q}%", f"%{q}%", f"%{q}%"])
        params_b.append(lim)
        rows = conn.execute(
            sql.SQL(
                "SELECT id, slug, title, lead_in, is_published, publish_at "
                "FROM blog_posts WHERE {} ORDER BY id DESC LIMIT %s"
            ).format(sql.SQL(" AND ").join(clauses_b)),
            tuple(params_b),
        ).fetchall()
        return (
            {
                "ok": True,
                "posts": [
                    {
                        "id": r[0],
                        "slug": r[1],
                        "title": r[2],
                        "summary": r[3],
                        "is_published": r[4],
                        "publish_at": r[5].isoformat() if r[5] else None,
                    }
                    for r in rows
                ],
            },
            None,
        )

    if name == "update_blog_post":
        target = _find_cms_record(conn, "blog_posts", args.get("post_id"), str(args.get("title_match") or args.get("title") or ""), has_slug=True)
        if not target:
            return ({"ok": False, "error": "Blog post not found. Use list_blog_posts to find the post ID or exact title."}, None)
        pid, _ = target
        sets = [sql.SQL("updated_at = now()")]
        params_bu: list = []
        if args.get("title"):
            sets.append(sql.SQL("title = %s"))
            params_bu.append(str(args["title"]).strip())
        if "summary" in args and args["summary"] is not None:
            sets.append(sql.SQL("lead_in = %s"))
            params_bu.append(str(args["summary"]).strip())
        if args.get("body"):
            sets.append(sql.SQL("body = %s"))
            params_bu.append(_format_blog_body(str(args["body"])))
        if "is_published" in args and args["is_published"] is not None:
            sets.append(sql.SQL("is_published = %s"))
            params_bu.append(bool(args["is_published"]))
        params_bu.append(pid)
        row = conn.execute(
            sql.SQL("UPDATE blog_posts SET {} WHERE id = %s RETURNING id, slug, title, is_published").format(
                sql.SQL(", ").join(sets)
            ),
            tuple(params_bu),
        ).fetchone()
        return (
            {"ok": True, "post_id": row[0], "slug": row[1], "title": row[2], "is_published": row[3]},
            {"tool": name, "summary": f"Updated blog post '{row[2]}' ({'published' if row[3] else 'draft'})", "route": "/app/blog-manage"},
        )

    if name == "create_calendar_event":
        title = str(args.get("title") or "").strip()
        ev_date = date.fromisoformat(str(args["event_date"]).strip())
        start_time = str(args.get("start_time") or "").strip()
        location = str(args.get("location") or "").strip()
        desc = str(args.get("description") or "").strip()
        row = conn.execute(
            "INSERT INTO calendar_events (title, event_date, start_time, location, description, is_public, created_by) "
            "VALUES (%s, %s, %s, %s, %s, TRUE, %s) RETURNING id",
            (title, ev_date, start_time, location, desc, username),
        ).fetchone()
        return (
            {"ok": True, "event_id": row[0], "title": title, "event_date": ev_date.isoformat()},
            {"tool": name, "summary": f"Created calendar event: {title} ({ev_date.isoformat()})", "route": "/app/calendar-manage"},
        )

    if name == "update_urgent_alert":
        from ..auth import is_demo_mode
        if is_demo_mode():
            return {"ok": False, "error": "Updating urgent alerts is disabled in demo mode"}, None
        enabled = bool(args.get("enabled", False))
        msg = str(args.get("message") or "").strip()
        conn.execute(
            "UPDATE agenda_preferences SET alert_enabled = %s, alert_message = %s, updated_at = now() WHERE id = 1",
            (enabled, msg if enabled else ""),
        )
        return (
            {"ok": True, "urgent_alert_enabled": enabled, "message": msg},
            {"tool": name, "summary": f"{'Enabled' if enabled else 'Cleared'} urgent alert banner", "route": "/app/preferences-general"},
        )

    if name == "list_agendas":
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
                        "id": r[0],
                        "title": r[1],
                        "body": r[2],
                        "meeting_date": r[3].isoformat() if r[3] else None,
                        "meeting_time": r[4],
                        "status": r[5],
                    }
                    for r in rows
                ],
            },
            None,
        )

    if name == "search_agendas":
        q = str(args.get("query") or "").strip()
        lim = max(1, min(int(args.get("limit") or 6), 15))
        if not q:
            return ({"ok": False, "error": "query is required"}, None)
        can_see_drafts = has_permission(user, "agendas.manage")
        vis_clause = sql.SQL("TRUE") if can_see_drafts else sql.SQL("(a.finalized_at IS NOT NULL OR STARTS_WITH(LOWER(a.status), 'finalized'))")
        terms = _extract_search_terms(q) or [q]
        like_q = f"%{q}%"
        term_likes = [f"%{t}%" for t in terms]
        term_conds_a = sql.SQL(" AND ").join(
            sql.SQL("(a.title ILIKE %s OR a.body ILIKE %s OR a.uploaded_packet_text ILIKE %s OR a.uploaded_minutes_text ILIKE %s)")
            for _ in term_likes
        )
        term_params_a = [p for lk in term_likes for p in (lk, lk, lk, lk)]
        term_conds_ai = sql.SQL(" AND ").join(
            sql.SQL("(ai.title ILIKE %s OR ai.description ILIKE %s OR ai.recommended_motion ILIKE %s OR ai.minutes_notes ILIKE %s)")
            for _ in term_likes
        )
        term_params_ai = [p for lk in term_likes for p in (lk, lk, lk, lk)]
        rows = conn.execute(
            sql.SQL(
                "SELECT a.id, a.title, a.body, a.meeting_date, a.status, "
                "  a.uploaded_packet_name, a.uploaded_minutes_name, "
                "  CASE WHEN a.uploaded_packet_text != '' THEN "
                "    ts_headline('english', a.uploaded_packet_text, websearch_to_tsquery('english', %s), "
                "                'MaxWords=45, MinWords=15, StartSel=**, StopSel=**, MaxFragments=2, FragmentDelimiter= ... ') "
                "  ELSE '' END AS packet_snip, "
                "  CASE WHEN a.uploaded_minutes_text != '' THEN "
                "    ts_headline('english', a.uploaded_minutes_text, websearch_to_tsquery('english', %s), "
                "                'MaxWords=45, MinWords=15, StartSel=**, StopSel=**, MaxFragments=2, FragmentDelimiter= ... ') "
                "  ELSE '' END AS minutes_snip, "
                "  a.uploaded_packet_text, a.uploaded_minutes_text "
                "FROM agendas a "
                "WHERE {} AND ( "
                "  a.title ILIKE %s OR a.body ILIKE %s "
                "  OR to_tsvector('english', coalesce(a.title, '') || ' ' || coalesce(a.body, '') || ' ' || coalesce(a.uploaded_packet_text, '') || ' ' || coalesce(a.uploaded_minutes_text, '')) @@ websearch_to_tsquery('english', %s) "
                "  OR ({}) "
                "  OR EXISTS (SELECT 1 FROM agenda_items ai WHERE ai.agenda_id = a.id AND ({})) "
                ") "
                "ORDER BY a.meeting_date DESC NULLS LAST, a.id DESC LIMIT %s"
            ).format(vis_clause, term_conds_a, term_conds_ai),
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
            ag_id = r[0]
            item_rows = conn.execute(
                sql.SQL(
                    "SELECT ai.title, ai.section, ai.description FROM agenda_items ai "
                    "WHERE ai.agenda_id = %s AND ({}) "
                    "ORDER BY ai.position ASC, ai.id ASC LIMIT 4"
                ).format(term_conds_ai),
                (ag_id, *term_params_ai),
            ).fetchall()
            p_snip = " ".join((r[7] or "").split()) or _fallback_excerpt(r[9] or "")
            m_snip = " ".join((r[8] or "").split()) or _fallback_excerpt(r[10] or "")
            agendas_out.append({
                "id": ag_id,
                "title": r[1],
                "body": r[2],
                "meeting_date": r[3].isoformat() if r[3] else None,
                "status": r[4],
                "uploaded_packet_name": r[5] or "",
                "uploaded_minutes_name": r[6] or "",
                "packet_excerpt": _wrap_untrusted(p_snip[:600]) if p_snip else "",
                "minutes_excerpt": _wrap_untrusted(m_snip[:600]) if m_snip else "",
                "matched_items": [
                    {"title": ir[0], "section": ir[1], "description": (ir[2] or "")[:200]}
                    for ir in item_rows
                ],
            })
        return ({"ok": True, "agendas": agendas_out}, None)

    if name == "finalize_agenda":
        ag_id = int(args["agenda_id"])
        cat_row = conn.execute("SELECT categories FROM agenda_preferences WHERE id = 1").fetchone()
        fin_status = "Finalized Agendas"
        if cat_row and isinstance(cat_row[0], list):
            for c in cat_row[0]:
                if isinstance(c, dict) and (c.get("warn_on_leave") or str(c.get("name", "")).lower().startswith("finalized")):
                    fin_status = c["name"]
                    break
        row = conn.execute(
            "UPDATE agendas SET status = %s, finalized_at = COALESCE(finalized_at, now()), updated_at = now() "
            "WHERE id = %s RETURNING id, title, status",
            (fin_status, ag_id),
        ).fetchone()
        if not row:
            return {"ok": False, "error": f"Agenda #{ag_id} not found"}, None
        return (
            {"ok": True, "agenda_id": row[0], "title": row[1], "status": row[2]},
            {"tool": name, "summary": f"Finalized agenda #{row[0]}: {row[1]}", "route": f"/app/agendas/{row[0]}"},
        )


    return None
