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

from datetime import date, datetime, timezone
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from psycopg.types.json import Jsonb

from ..ai_tools_ext import (
    EXT_READ_ONLY_TOOLS,
    EXT_TOOL_ACCESS,
    EXT_TOOL_DECLARATIONS,
    describe_ext_action,
    execute_ext_tool,
)
from ..audit import record_audit
from ..auth import current_user, has_permission, is_demo_mode, is_managed_hosting, require_admin, require_infra_admin, require_not_demo_mode, require_permission
from ..db import pool
from ..external_search import normalize_external_urls, search_external_websites
from ..registry import is_feature_enabled, is_module_enabled
from .declarations import *  # noqa: F401,F403

def _execute_tool(name: str, args: dict, user: dict) -> tuple[dict, dict | None]:
    """Execute a validated tool call after enforcing module and permission checks."""
    denied = _check_tool_access(name, user)
    if denied:
        return {"ok": False, "error": denied}, None

    if name == "search_external_website":
        if is_demo_mode():
            return {"ok": False, "error": "External website search is disabled in Demo Mode."}, None
        ext_urls = _load_external_search_urls()
        if not ext_urls:
            return {"ok": False, "error": "No external websites are configured."}, None
        q = str(args.get("query") or "").strip()
        site_url = str(args.get("site_url") or "").strip()
        return search_external_websites(q, ext_urls, site_url), None
    username = user["username"]
    with pool.connection() as conn:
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
                if isinstance(c, dict) and c.get("is_final") and c.get("name")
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
                if isinstance(c, dict) and c.get("is_final") and c.get("name")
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
            sets = []
            params = []
            for arg_k, db_col in col_map.items():
                if args.get(arg_k) is not None:
                    sets.append(f"{db_col} = %s")
                    params.append(str(args[arg_k]).strip())
            if not sets:
                return {"ok": False, "error": "No fields provided to update"}, None
            params.extend([item_id, ag_id])
            conn.execute(
                f"UPDATE agenda_items SET {', '.join(sets)} WHERE id = %s AND agenda_id = %s",
                tuple(params),
            )
            new_title = str(args.get("title") or it_row[1]).strip()
            return (
                {"ok": True, "item_id": item_id, "agenda_id": ag_id, "title": new_title},
                {"tool": name, "summary": f"Updated item #{item_id} ('{new_title}') on {ag_exists[1]}", "route": f"/app/agendas/{ag_id}"},
            )

        if name == "add_agenda_item_attachment":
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
            clauses = ["1=1"]
            params: list = []
            if not has_permission(user, "notices.manage"):
                clauses.append("is_published = TRUE")
            elif st == "draft":
                clauses.append("is_published = FALSE")
            elif st == "published":
                clauses.append("is_published = TRUE")
            if q:
                clauses.append("(title ILIKE %s OR summary ILIKE %s)")
                params.extend([f"%{q}%", f"%{q}%"])
            params.append(lim)
            rows = conn.execute(
                f"SELECT id, title, category, summary, is_published, publish_at FROM city_notices WHERE {' AND '.join(clauses)} ORDER BY id DESC LIMIT %s",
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
            sets = ["updated_at = now()"]
            params_u: list = []
            if args.get("title"):
                sets.append("title = %s")
                params_u.append(str(args["title"]).strip())
            if args.get("category"):
                raw_cat = str(args["category"]).strip().lower()
                cat_map = {"notice": "notice", "news": "news", "bid": "bid", "bid / rfp": "bid", "rfp": "bid", "job": "job", "job posting": "job"}
                sets.append("category = %s")
                params_u.append(cat_map.get(raw_cat, "notice"))
            if "summary" in args and args["summary"] is not None:
                sets.append("summary = %s")
                params_u.append(str(args["summary"]).strip())
            if args.get("body"):
                sets.append("body = %s")
                params_u.append(str(args["body"]).strip())
            if "is_public" in args and args["is_public"] is not None:
                sets.append("is_published = %s")
                params_u.append(bool(args["is_public"]))
            params_u.append(nid)
            row = conn.execute(
                f"UPDATE city_notices SET {', '.join(sets)} WHERE id = %s RETURNING id, title, is_published",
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
            if not has_permission(user, "blog.manage"):
                clauses.append(
                    "is_published = TRUE AND publish_at <= now() "
                    "AND (expires_at IS NULL OR expires_at >= CURRENT_DATE) "
                    "AND category_id IN (SELECT id FROM blog_categories WHERE is_public = TRUE)"
                )
            elif st == "draft":
                clauses.append("is_published = FALSE")
            elif st == "published":
                clauses.append("is_published = TRUE")
            if q:
                clauses.append("(title ILIKE %s OR lead_in ILIKE %s OR slug ILIKE %s)")
                params_b.extend([f"%{q}%", f"%{q}%", f"%{q}%"])
            params_b.append(lim)
            rows = conn.execute(
                f"SELECT id, slug, title, lead_in, is_published, publish_at FROM blog_posts WHERE {' AND '.join(clauses)} ORDER BY id DESC LIMIT %s",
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
            sets = ["updated_at = now()"]
            params_bu: list = []
            if args.get("title"):
                sets.append("title = %s")
                params_bu.append(str(args["title"]).strip())
            if "summary" in args and args["summary"] is not None:
                sets.append("lead_in = %s")
                params_bu.append(str(args["summary"]).strip())
            if args.get("body"):
                sets.append("body = %s")
                params_bu.append(_format_blog_body(str(args["body"])))
            if "is_published" in args and args["is_published"] is not None:
                sets.append("is_published = %s")
                params_bu.append(bool(args["is_published"]))
            params_bu.append(pid)
            row = conn.execute(
                f"UPDATE blog_posts SET {', '.join(sets)} WHERE id = %s RETURNING id, slug, title, is_published",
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
            where_sql = "" if has_permission(user, "agendas.manage") else "WHERE (finalized_at IS NOT NULL OR STARTS_WITH(LOWER(status), 'finalized')) "
            rows = conn.execute(
                f"SELECT id, title, body, meeting_date, meeting_time, status FROM agendas {where_sql}ORDER BY meeting_date DESC NULLS LAST, id DESC LIMIT %s",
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
            can_see_drafts = has_permission(user, "agendas.manage") or has_permission(user, "agendas.submit")
            vis_clause = "TRUE" if can_see_drafts else "(a.finalized_at IS NOT NULL OR STARTS_WITH(LOWER(a.status), 'finalized'))"
            terms = _extract_search_terms(q) or [q]
            like_q = f"%{q}%"
            term_likes = [f"%{t}%" for t in terms]
            term_conds_a = " AND ".join(
                "(a.title ILIKE %s OR a.body ILIKE %s OR a.uploaded_packet_text ILIKE %s OR a.uploaded_minutes_text ILIKE %s)"
                for _ in term_likes
            )
            term_params_a = [p for lk in term_likes for p in (lk, lk, lk, lk)]
            term_conds_ai = " AND ".join(
                "(ai.title ILIKE %s OR ai.description ILIKE %s OR ai.recommended_motion ILIKE %s OR ai.minutes_notes ILIKE %s)"
                for _ in term_likes
            )
            term_params_ai = [p for lk in term_likes for p in (lk, lk, lk, lk)]
            rows = conn.execute(
                f"SELECT a.id, a.title, a.body, a.meeting_date, a.status, "
                f"  a.uploaded_packet_name, a.uploaded_minutes_name, "
                f"  CASE WHEN a.uploaded_packet_text != '' THEN "
                f"    ts_headline('english', a.uploaded_packet_text, websearch_to_tsquery('english', %s), "
                f"                'MaxWords=45, MinWords=15, StartSel=**, StopSel=**, MaxFragments=2, FragmentDelimiter= ... ') "
                f"  ELSE '' END AS packet_snip, "
                f"  CASE WHEN a.uploaded_minutes_text != '' THEN "
                f"    ts_headline('english', a.uploaded_minutes_text, websearch_to_tsquery('english', %s), "
                f"                'MaxWords=45, MinWords=15, StartSel=**, StopSel=**, MaxFragments=2, FragmentDelimiter= ... ') "
                f"  ELSE '' END AS minutes_snip, "
                f"  a.uploaded_packet_text, a.uploaded_minutes_text "
                f"FROM agendas a "
                f"WHERE {vis_clause} AND ( "
                f"  a.title ILIKE %s OR a.body ILIKE %s "
                f"  OR to_tsvector('english', coalesce(a.title, '') || ' ' || coalesce(a.body, '') || ' ' || coalesce(a.uploaded_packet_text, '') || ' ' || coalesce(a.uploaded_minutes_text, '')) @@ websearch_to_tsquery('english', %s) "
                f"  OR ({term_conds_a}) "
                f"  OR EXISTS (SELECT 1 FROM agenda_items ai WHERE ai.agenda_id = a.id AND ({term_conds_ai})) "
                f") "
                f"ORDER BY a.meeting_date DESC NULLS LAST, a.id DESC LIMIT %s",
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
                    f"SELECT ai.title, ai.section, ai.description FROM agenda_items ai "
                    f"WHERE ai.agenda_id = %s AND ({term_conds_ai}) "
                    f"ORDER BY ai.position ASC, ai.id ASC LIMIT 4",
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
                    "packet_excerpt": p_snip[:600] if p_snip else "",
                    "minutes_excerpt": m_snip[:600] if m_snip else "",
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

        if name == "create_permit":
            req_type = str(args.get("permit_type_name") or "").strip()
            req_use = str(args.get("permit_use_name") or "").strip()
            prop_addr = str(args.get("property_address") or "").strip()
            app_name = str(args.get("applicant_name") or username or "Admin Intake").strip()
            app_email = str(args.get("applicant_email") or "").strip()
            app_phone = str(args.get("applicant_phone") or "").strip()
            desc = str(args.get("description") or "").strip()

            t_row = conn.execute(
                "SELECT id, name, kind FROM permit_types WHERE LOWER(name) = LOWER(%s) "
                "UNION ALL SELECT id, name, kind FROM permit_types WHERE name ILIKE %s LIMIT 1",
                (req_type, f"%{req_type}%"),
            ).fetchone()
            if not t_row:
                return {"ok": False, "error": f"Permit type '{req_type}' not found"}, None
            t_id, t_name, t_kind = t_row

            u_row = None
            if req_use:
                u_row = conn.execute(
                    "SELECT id, name, fee_amount FROM permit_uses WHERE permit_type_id = %s AND (LOWER(name) = LOWER(%s) OR name ILIKE %s) LIMIT 1",
                    (t_id, req_use, f"%{req_use}%"),
                ).fetchone()
            if not u_row:
                u_row = conn.execute(
                    "SELECT id, name, fee_amount FROM permit_uses WHERE permit_type_id = %s ORDER BY sort_order ASC, id ASC LIMIT 1",
                    (t_id,),
                ).fetchone()
            u_id = u_row[0] if u_row else None
            u_name = u_row[1] if u_row else t_name
            fee_amt = u_row[2] if u_row else ""

            year = datetime.now(timezone.utc).year
            row = conn.execute(
                "INSERT INTO permits "
                "(permit_number, applicant_username, permit_type_id, permit_use_id, permit_type_name, permit_use_name, "
                " applicant_name, applicant_email, applicant_phone, property_address, project_description, fee_amount, accepted_terms, permit_kind, status) "
                "VALUES ('TEMP', %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, TRUE, %s, 'submitted') RETURNING id",
                (username, t_id, u_id, t_name, u_name, app_name, app_email, app_phone, prop_addr, desc, fee_amt, t_kind or "construction"),
            ).fetchone()
            pid = row[0]
            pnum = f"PRM-{year}-{pid:04d}"
            conn.execute("UPDATE permits SET permit_number = %s WHERE id = %s", (pnum, pid))
            return (
                {"ok": True, "permit_id": pid, "permit_number": pnum, "permit_type": t_name, "permit_use": u_name, "property_address": prop_addr, "fee_amount": fee_amt},
                {"tool": name, "summary": f"Created {t_name} ({pnum}) for {prop_addr}", "route": "/app/permits-review"},
            )

        if name == "update_permit_status":
            pnum = str(args.get("permit_number") or "").strip()
            status = str(args.get("status") or "").strip().lower()
            notes = str(args.get("notes") or "").strip()
            row = conn.execute(
                "UPDATE permits SET status = %s, review_notes = CASE WHEN %s <> '' THEN %s ELSE review_notes END, "
                "reviewed_by = %s, updated_at = now() WHERE UPPER(permit_number) = UPPER(%s) RETURNING id, permit_number, status",
                (status, notes, notes, username, pnum),
            ).fetchone()
            if not row:
                return {"ok": False, "error": f"Permit '{pnum}' not found"}, None
            return (
                {"ok": True, "permit_number": row[1], "status": row[2]},
                {"tool": name, "summary": f"Updated {row[1]} status to {row[2]}", "route": "/app/permits-review"},
            )

        if name == "schedule_inspection":
            pnum = str(args.get("permit_number") or "").strip()
            itype = str(args.get("inspection_type") or "Site Inspection").strip()
            sdate = str(args.get("scheduled_date") or "").strip()
            insp = str(args.get("inspector") or "").strip()
            notes = str(args.get("notes") or "").strip()
            p_row = conn.execute("SELECT id, permit_number FROM permits WHERE UPPER(permit_number) = UPPER(%s)", (pnum,)).fetchone()
            if not p_row:
                return {"ok": False, "error": f"Permit '{pnum}' not found"}, None
            row = conn.execute(
                "INSERT INTO permit_inspections (permit_id, inspection_type, scheduled_date, inspector, result, notes) "
                "VALUES (%s, %s, %s, %s, 'scheduled', %s) RETURNING id",
                (p_row[0], itype, sdate, insp, notes),
            ).fetchone()
            return (
                {"ok": True, "inspection_id": row[0], "permit_number": p_row[1], "inspection_type": itype, "scheduled_date": sdate},
                {"tool": name, "summary": f"Scheduled {itype} on {p_row[1]} for {sdate}", "route": "/app/field-inspector"},
            )

        if name == "list_permits":
            q = str(args.get("query") or "").strip()
            st_f = str(args.get("status") or "").strip().lower()
            like = f"%{q}%"
            rows = conn.execute(
                "SELECT permit_number, permit_type_name, permit_use_name, property_address, status, fee_amount "
                "FROM permits WHERE (%s = '' OR property_address ILIKE %s OR permit_number ILIKE %s OR permit_type_name ILIKE %s) "
                "AND (%s = '' OR status = %s) ORDER BY id DESC LIMIT 12",
                (q, like, like, like, st_f, st_f),
            ).fetchall()
            return (
                {"ok": True, "permits": [{"permit_number": r[0], "type": r[1], "use": r[2], "address": r[3], "status": r[4], "fee": r[5]} for r in rows]},
                None,
            )

        if name == "get_permit_details":
            pnum = str(args.get("permit_number") or "").strip()
            row = conn.execute(
                "SELECT id, permit_number, permit_type_name, permit_use_name, applicant_name, applicant_email, "
                "applicant_phone, owner_name, property_address, parcel_id, project_description, estimated_value, "
                "status, fee_amount, payment_status, review_notes, custom_data, planning_data "
                "FROM permits WHERE UPPER(permit_number) = UPPER(%s)",
                (pnum,),
            ).fetchone()
            if not row:
                return {"ok": False, "error": f"Permit '{pnum}' not found"}, None
            docs = conn.execute(
                "SELECT filename, doc_category, content_type, size_bytes FROM permit_documents WHERE permit_id = %s ORDER BY id ASC",
                (row[0],),
            ).fetchall()
            return (
                {
                    "ok": True,
                    "permit": {
                        "permit_number": row[1],
                        "type": row[2],
                        "use": row[3],
                        "applicant_name": row[4],
                        "applicant_email": row[5],
                        "applicant_phone": row[6],
                        "owner_name": row[7],
                        "property_address": row[8],
                        "parcel_id": row[9],
                        "project_description": row[10],
                        "estimated_value": row[11],
                        "status": row[12],
                        "fee_amount": row[13],
                        "payment_status": row[14],
                        "review_notes": row[15],
                        "custom_data": row[16] or {},
                        "planning_data": row[17] or {},
                        "documents": [
                            {"filename": d[0], "doc_type": d[1], "content_type": d[2], "size_bytes": d[3]}
                            for d in docs
                        ],
                    },
                },
                None,
            )

        if name == "list_complaints":
            q = str(args.get("query") or "").strip()
            st_f = str(args.get("status") or "").strip().lower()
            like = f"%{q}%"
            is_mgr = has_permission(user, "complaints.manage")
            owner_clause = "" if is_mgr else "AND complainant_user_id = %s "
            c_params: list = [q, like, like, like, like, st_f, st_f]
            if not is_mgr:
                c_params.append(user["id"])
            rows = conn.execute(
                "SELECT complaint_number, subject_property_address, ordinance_section, conduct_description, status, enforcement_stage, date_observed "
                "FROM complaints WHERE (%s = '' OR complaint_number ILIKE %s OR subject_property_address ILIKE %s OR ordinance_section ILIKE %s OR conduct_description ILIKE %s) "
                f"AND (%s = '' OR LOWER(status) = %s) {owner_clause}ORDER BY id DESC LIMIT 12",
                tuple(c_params),
            ).fetchall()
            return (
                {
                    "ok": True,
                    "complaints": [
                        {
                            "complaint_number": r[0],
                            "property_address": r[1],
                            "ordinance_section": r[2],
                            "description": (r[3] or "")[:300],
                            "status": r[4],
                            "enforcement_stage": r[5],
                            "date_observed": r[6],
                        }
                        for r in rows
                    ],
                },
                None,
            )

        if name == "get_complaint_details":
            cnum = str(args.get("complaint_number") or "").strip()
            candidates = [cnum]
            m_cmp = re.match(r"^(CMP-\d{4}-)(\d+)$", cnum, re.IGNORECASE)
            if m_cmp:
                candidates.append(f"{m_cmp.group(1)}{int(m_cmp.group(2)):04d}")
            row = None
            is_mgr = has_permission(user, "complaints.manage")
            owner_clause = "" if is_mgr else " AND complainant_user_id = %s"
            for cand in candidates:
                c_q_params = (cand,) if is_mgr else (cand, user["id"])
                row = conn.execute(
                    "SELECT id, complaint_number, intake_channel, is_anonymous, complainant_name, "
                    "subject_property_address, subject_person_name, ordinance_section, conduct_description, "
                    "date_observed, status, assigned_to, investigation_report, enforcement_stage, "
                    "nov_required_action, nov_compliance_deadline, final_resolution "
                    f"FROM complaints WHERE UPPER(complaint_number) = UPPER(%s){owner_clause}",
                    c_q_params,
                ).fetchone()
                if row:
                    break
            if not row:
                return {"ok": False, "error": f"Complaint '{cnum}' not found"}, None
            can_private = has_permission(user, "complaints.view_private")
            docs = conn.execute(
                "SELECT filename, doc_category, title, content_type, size_bytes, is_confidential "
                "FROM complaint_documents WHERE complaint_id = %s ORDER BY id ASC",
                (row[0],),
            ).fetchall()
            return (
                {
                    "ok": True,
                    "complaint": {
                        "complaint_number": row[1],
                        "intake_channel": row[2],
                        "is_anonymous": row[3],
                        "complainant_name": (row[4] if can_private and not row[3] else "[Redacted]"),
                        "subject_property_address": row[5],
                        "subject_person_name": row[6],
                        "ordinance_section": row[7],
                        "conduct_description": row[8],
                        "date_observed": row[9],
                        "status": row[10],
                        "assigned_to": row[11],
                        "investigation_report": row[12],
                        "enforcement_stage": row[13],
                        "nov_required_action": row[14],
                        "nov_compliance_deadline": row[15],
                        "final_resolution": row[16],
                        "documents": [
                            {"filename": d[0], "category": d[1], "title": d[2], "content_type": d[3], "size_bytes": d[4]}
                            for d in docs
                            if can_private or not d[5]
                        ],
                    },
                },
                None,
            )

        if name == "create_complaint":
            addr = str(args.get("property_address") or "").strip()
            desc = str(args.get("description") or "").strip()
            ord_sec = str(args.get("ordinance_section") or "").strip()
            cname = str(args.get("complainant_name") or "").strip()
            anon = bool(args.get("is_anonymous", not bool(cname)))
            year = datetime.now(timezone.utc).year
            row = conn.execute(
                "INSERT INTO complaints (complaint_number, intake_channel, is_anonymous, complainant_name, subject_property_address, ordinance_section, conduct_description) "
                "VALUES ('TEMP', 'staff_oral', %s, %s, %s, %s, %s) RETURNING id",
                (anon, cname, addr, ord_sec, desc),
            ).fetchone()
            cid = row[0]
            cnum = f"CMP-{year}-{cid:04d}"
            conn.execute("UPDATE complaints SET complaint_number = %s WHERE id = %s", (cnum, cid))
            return (
                {"ok": True, "complaint_id": cid, "complaint_number": cnum, "property_address": addr},
                {"tool": name, "summary": f"Logged complaint {cnum}" + (f" ({addr})" if addr else ""), "route": "/app/complaints-manage"},
            )

        if name == "create_work_order":
            cat = str(args.get("category") or "Pothole / Street").strip()
            loc = str(args.get("location") or "").strip()
            desc = str(args.get("description") or "").strip()
            prio = str(args.get("priority") or "normal").strip().lower()
            if prio not in ("low", "normal", "high", "urgent"):
                prio = "normal"
            year = datetime.now(timezone.utc).year
            row = conn.execute(
                "INSERT INTO public_works_orders (work_order_number, category, location, description, priority) "
                "VALUES ('TEMP', %s, %s, %s, %s) RETURNING id",
                (cat, loc, desc, prio),
            ).fetchone()
            wid = row[0]
            wnum = f"WO-{year}-{wid:04d}"
            conn.execute("UPDATE public_works_orders SET work_order_number = %s WHERE id = %s", (wnum, wid))
            return (
                {"ok": True, "work_order_id": wid, "work_order_number": wnum, "location": loc},
                {"tool": name, "summary": f"Created work order {wnum} ({loc})", "route": "/app/complaints-manage"},
            )

        if name == "create_public_record":
            title = str(args.get("title") or "").strip()
            cat = str(args.get("category") or "Policy").strip()
            cp = str(args.get("counterparty") or "").strip()
            notes = str(args.get("notes") or "").strip()
            is_pub = bool(args.get("is_public", True))
            year = datetime.now(timezone.utc).year
            row = conn.execute(
                "INSERT INTO repository_documents (doc_number, category, title, counterparty, notes, is_public, created_by) "
                "VALUES ('TEMP', %s, %s, %s, %s, %s, %s) RETURNING id",
                (cat, title, cp, notes, is_pub, username),
            ).fetchone()
            did = row[0]
            dnum = f"REC-{year}-{did:04d}"
            conn.execute("UPDATE repository_documents SET doc_number = %s WHERE id = %s", (dnum, did))
            return (
                {"ok": True, "record_id": did, "doc_number": dnum, "title": title, "category": cat},
                {"tool": name, "summary": f"Created {cat} {dnum}: {title}", "route": "/app/records-repo"},
            )

        if name == "search_records":
            q = str(args.get("query") or "").strip()
            terms = _extract_search_terms(q)
            pub_only = not has_permission(user, "records.manage")
            pub_sql_d = " AND d.is_public = TRUE" if pub_only else ""
            if not terms:
                rows = conn.execute(
                    "SELECT id, doc_number, category, title, notes, tags, is_public FROM repository_documents "
                    + ("WHERE is_public = TRUE " if pub_only else "")
                    + "ORDER BY id DESC LIMIT 10"
                ).fetchall()
            else:
                conds = " OR ".join(
                    "(d.title ILIKE %s OR d.notes ILIKE %s OR d.tags ILIKE %s OR d.doc_number ILIKE %s OR f.filename ILIKE %s)"
                    for _ in terms
                )
                params: list = []
                for t in terms:
                    like = f"%{t}%"
                    params.extend([like, like, like, like, like])
                rows = conn.execute(
                    f"SELECT DISTINCT d.id, d.doc_number, d.category, d.title, d.notes, d.tags, d.is_public "
                    f"FROM repository_documents d LEFT JOIN repository_files f ON f.document_id = d.id "
                    f"WHERE ({conds}){pub_sql_d} ORDER BY d.id DESC LIMIT 10",
                    tuple(params),
                ).fetchall()
            records = []
            for r in rows:
                files = conn.execute(
                    "SELECT id, filename, content_type, size_bytes FROM repository_files WHERE document_id = %s ORDER BY id ASC",
                    (r[0],),
                ).fetchall()
                records.append({
                    "id": r[0],
                    "doc_number": r[1],
                    "category": r[2],
                    "title": r[3],
                    "notes": (r[4] or "")[:500],
                    "tags": r[5] or "",
                    "is_public": r[6],
                    "files": [
                        {"file_id": f[0], "filename": f[1], "content_type": f[2], "size_bytes": f[3]}
                        for f in files
                    ],
                })
            return ({"ok": True, "records": records}, None)

        if name == "read_record_file":
            fid = int(args.get("file_id"))
            pub_only = not has_permission(user, "records.manage")
            frow = conn.execute(
                "SELECT f.filename, f.content_type, f.object_key "
                "FROM repository_files f "
                "JOIN repository_documents d ON d.id = f.document_id "
                "WHERE f.id = %s" + (" AND d.is_public = TRUE" if pub_only else ""),
                (fid,),
            ).fetchone()
            if not frow:
                return ({"ok": False, "error": f"File id {fid} not found"}, None)
            fname_doc, ctype, obj_key = frow[0], frow[1] or "", frow[2]
            from ..storage import get_storage_client
            bucket = (os.environ.get("S3_BUCKET") or "civicdesk-records").strip()
            obj = get_storage_client().get_object(bucket, obj_key)
            try:
                data = obj.read()
            finally:
                obj.close()
                obj.release_conn()
            text, truncated = _extract_document_text(fname_doc, ctype, data)
            return (
                {"ok": True, "file_id": fid, "filename": fname_doc, "text": text, "truncated": truncated},
                None,
            )

        if name == "search_city_code":
            q = str(args.get("query") or "").strip()
            terms = _extract_search_terms(q)
            pub_code_clause = "" if has_permission(user, "codification.manage") else "s.is_published = TRUE AND COALESCE(c.is_published, TRUE) = TRUE"
            if not terms:
                where_sql = f"WHERE {pub_code_clause} " if pub_code_clause else ""
                rows = conn.execute(
                    "SELECT s.section_number, s.title, s.body, c.title, p.section_number, p.title "
                    "FROM code_sections s "
                    "LEFT JOIN code_chapters c ON c.id = s.chapter_id "
                    "LEFT JOIN code_sections p ON p.id = s.parent_id "
                    f"{where_sql}ORDER BY s.sort_order ASC, s.id ASC LIMIT 10"
                ).fetchall()
                index_rows = [(r[0], r[1], r[3]) for r in rows]
            else:
                # Score title/section matches higher than body-only matches; ignore hyphens (e.g. nonconforming vs non-conforming)
                score_parts = []
                score_params: list = []
                where_parts = []
                where_params: list = []
                for t in terms:
                    like_nh = f"%{t.replace('-', '')}%"
                    where_parts.append(
                        "(REPLACE(s.section_number, '-', '') ILIKE %s "
                        "OR REPLACE(s.title, '-', '') ILIKE %s "
                        "OR REPLACE(s.body, '-', '') ILIKE %s)"
                    )
                    where_params.extend([like_nh, like_nh, like_nh])
                    score_parts.append(
                        "(CASE "
                        "WHEN REPLACE(s.section_number, '-', '') ILIKE %s THEN 5 "
                        "WHEN REPLACE(s.title, '-', '') ILIKE %s THEN 3 "
                        "WHEN REPLACE(s.body, '-', '') ILIKE %s THEN 1 "
                        "ELSE 0 END)"
                    )
                    score_params.extend([like_nh, like_nh, like_nh])
                score_expr = " + ".join(score_parts)
                where_expr = " OR ".join(where_parts)
                full_where = f"({where_expr}) AND {pub_code_clause}" if pub_code_clause else where_expr
                rows = conn.execute(
                    f"SELECT s.section_number, s.title, s.body, c.title, p.section_number, p.title, ({score_expr}) AS score "
                    f"FROM code_sections s "
                    f"LEFT JOIN code_chapters c ON c.id = s.chapter_id "
                    f"LEFT JOIN code_sections p ON p.id = s.parent_id "
                    f"WHERE {full_where} "
                    f"ORDER BY score DESC, s.sort_order ASC, s.id ASC LIMIT 12",
                    tuple(score_params + where_params),
                ).fetchall()
                index_rows = conn.execute(
                    f"SELECT s.section_number, s.title, c.title "
                    f"FROM code_sections s "
                    f"LEFT JOIN code_chapters c ON c.id = s.chapter_id "
                    f"WHERE {full_where} "
                    f"ORDER BY s.sort_order ASC, s.id ASC LIMIT 30",
                    tuple(where_params),
                ).fetchall()
            sections = []
            for r in rows:
                body_txt = (r[2] or "").strip()
                parent_label = f"{r[4]} {r[5]}".strip() if (r[4] or r[5]) else ""
                sections.append({
                    "section_number": r[0],
                    "title": r[1],
                    "chapter": r[3] or "",
                    "parent": parent_label,
                    "body": body_txt[:4500],
                    "truncated": len(body_txt) > 4500,
                })
            return (
                {
                    "ok": True,
                    "sections": sections,
                    "matching_index": [
                        {"section_number": ir[0], "title": ir[1], "chapter": ir[2] or ""}
                        for ir in index_rows
                    ],
                },
                None,
            )

        if name == "get_city_code_section":
            sec = str(args.get("section_number") or "").strip()
            pub_code_and = "" if has_permission(user, "codification.manage") else " AND s.is_published = TRUE AND COALESCE(c.is_published, TRUE) = TRUE"
            row = conn.execute(
                "SELECT s.section_number, s.title, s.body, c.title, p.section_number, p.title "
                "FROM code_sections s "
                "LEFT JOIN code_chapters c ON c.id = s.chapter_id "
                "LEFT JOIN code_sections p ON p.id = s.parent_id "
                f"WHERE s.section_number = %s{pub_code_and}",
                (sec,),
            ).fetchone()
            if not row:
                row = conn.execute(
                    "SELECT s.section_number, s.title, s.body, c.title, p.section_number, p.title "
                    "FROM code_sections s "
                    "LEFT JOIN code_chapters c ON c.id = s.chapter_id "
                    "LEFT JOIN code_sections p ON p.id = s.parent_id "
                    f"WHERE s.section_number ILIKE %s{pub_code_and} ORDER BY s.id ASC LIMIT 1",
                    (f"%{sec}%",),
                ).fetchone()
            if not row:
                return ({"ok": False, "error": f"Code section '{sec}' not found"}, None)
            body_txt = (row[2] or "").strip()
            parent_label = f"{row[4]} {row[5]}".strip() if (row[4] or row[5]) else ""
            return (
                {
                    "ok": True,
                    "section_number": row[0],
                    "title": row[1],
                    "chapter": row[3] or "",
                    "parent": parent_label,
                    "body": body_txt[:16000],
                    "truncated": len(body_txt) > 16000,
                },
                None,
            )

        if name == "search_portal_info":
            q = str(args.get("query") or "").strip()
            terms = _extract_search_terms(q) or [q]
            like_clauses_pages = " OR ".join("(title ILIKE %s OR summary ILIKE %s OR body ILIKE %s)" for _ in terms)
            p_params = [f"%{t}%" for t in terms for _ in range(3)]
            pages_pub = "" if has_permission(user, "pages.manage") else " AND is_public = TRUE"
            pages = conn.execute(
                f"SELECT title, summary, body FROM city_pages WHERE ({like_clauses_pages}){pages_pub} ORDER BY sort_order ASC LIMIT 5",
                tuple(p_params),
            ).fetchall()
            like_clauses_faqs = " OR ".join("(question ILIKE %s OR answer ILIKE %s)" for _ in terms)
            f_params = [f"%{t}%" for t in terms for _ in range(2)]
            faqs_pub = "" if has_permission(user, "directory.manage") else " AND is_public = TRUE"
            faqs = conn.execute(
                f"SELECT question, answer FROM city_faqs WHERE ({like_clauses_faqs}){faqs_pub} ORDER BY sort_order ASC LIMIT 5",
                tuple(f_params),
            ).fetchall()
            like_clauses_notices = " OR ".join("(title ILIKE %s OR summary ILIKE %s OR body ILIKE %s)" for _ in terms)
            notices_pub = (
                ""
                if has_permission(user, "notices.manage")
                else " AND is_published = TRUE AND (expires_at IS NULL OR expires_at >= CURRENT_DATE)"
            )
            notices = conn.execute(
                f"SELECT title, summary, body FROM city_notices WHERE ({like_clauses_notices}){notices_pub} ORDER BY id DESC LIMIT 5",
                tuple(p_params),
            ).fetchall()
            like_clauses_blog = " OR ".join("(title ILIKE %s OR lead_in ILIKE %s OR body ILIKE %s)" for _ in terms)
            blog_pub = (
                ""
                if has_permission(user, "blog.manage")
                else " AND is_published = TRUE AND publish_at <= now() AND (expires_at IS NULL OR expires_at >= CURRENT_DATE) AND category_id IN (SELECT id FROM blog_categories WHERE is_public = TRUE)"
            )
            posts = conn.execute(
                f"SELECT title, lead_in, body FROM blog_posts WHERE ({like_clauses_blog}){blog_pub} ORDER BY id DESC LIMIT 5",
                tuple(p_params),
            ).fetchall()
            return (
                {
                    "ok": True,
                    "pages": [{"title": r[0], "summary": r[1], "body": (r[2] or "")[:1500]} for r in pages],
                    "faqs": [{"question": r[0], "answer": (r[1] or "")[:1000]} for r in faqs],
                    "notices": [{"title": r[0], "summary": r[1], "body": (r[2] or "")[:1000]} for r in notices],
                    "blog_posts": [{"title": r[0], "lead_in": r[1], "body": (r[2] or "")[:1000]} for r in posts],
                },
                None,
            )

        if name == "create_directory_entry":
            entry_name = str(args.get("name") or "").strip()
            role = str(args.get("title_role") or "").strip()
            dept = str(args.get("department") or "").strip()
            email = str(args.get("email") or "").strip()
            phone = str(args.get("phone") or "").strip()
            elected = bool(args.get("is_elected", False))
            row = conn.execute(
                "INSERT INTO city_directory_entries (name, title_role, department, email, phone, is_elected) "
                "VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
                (entry_name, role, dept, email, phone, elected),
            ).fetchone()
            return (
                {"ok": True, "entry_id": row[0], "name": entry_name},
                {"tool": name, "summary": f"Added directory contact: {entry_name}", "route": "/app/directory-manage"},
            )

        if name == "create_faq":
            q = str(args.get("question") or "").strip()
            a = str(args.get("answer") or "").strip()
            cat = str(args.get("category") or "General").strip()
            row = conn.execute(
                "INSERT INTO city_faqs (question, answer, category) VALUES (%s, %s, %s) RETURNING id",
                (q, a, cat),
            ).fetchone()
            return (
                {"ok": True, "faq_id": row[0], "question": q},
                {"tool": name, "summary": f"Added FAQ: {q[:60]}", "route": "/app/directory-manage"},
            )

        if name == "create_page":
            title = str(args.get("title") or "").strip()
            summary = str(args.get("summary") or "").strip()
            body_txt = str(args.get("body") or "").strip()
            is_pub = bool(args.get("is_public", True))
            slug = _slugify(title, "page")
            existing = conn.execute(
                "SELECT id, is_public, slug FROM city_pages WHERE slug = %s OR LOWER(trim(title)) = LOWER(%s) ORDER BY id DESC LIMIT 1",
                (slug, title),
            ).fetchone()
            if existing:
                if not existing[1] and is_pub:
                    conn.execute(
                        "UPDATE city_pages SET "
                        "summary = COALESCE(NULLIF(%s, ''), summary), "
                        "body = COALESCE(NULLIF(%s, ''), body), "
                        "is_public = TRUE, updated_by = %s, updated_at = now() WHERE id = %s",
                        (summary, body_txt, username, existing[0]),
                    )
                    return (
                        {"ok": True, "page_id": existing[0], "slug": existing[2], "title": title, "is_public": True, "updated_existing": True},
                        {"tool": name, "summary": f"Published existing page: {title}", "route": "/app/pages-manage"},
                    )
                return (
                    {"ok": False, "error": f"A page titled '{title}' already exists (page_id={existing[0]}, slug={existing[2]}). Use update_page to modify or publish/unpublish it."},
                    None,
                )
            row = conn.execute(
                "INSERT INTO city_pages (slug, title, summary, body, is_public, updated_by) "
                "VALUES (%s, %s, %s, %s, %s, %s) RETURNING id, slug",
                (slug, title, summary, body_txt, is_pub, username),
            ).fetchone()
            return (
                {"ok": True, "page_id": row[0], "slug": row[1], "title": title, "is_public": is_pub},
                {"tool": name, "summary": f"Created page: {title}", "route": "/app/pages-manage"},
            )

        if name == "list_pages":
            lim = max(1, min(int(args.get("limit") or 10), 25))
            q = str(args.get("search") or "").strip()
            pub_only = not has_permission(user, "pages.manage")
            pub_and = " AND is_public = TRUE" if pub_only else ""
            if q:
                rows = conn.execute(
                    f"SELECT id, slug, title, summary, is_public, updated_at FROM city_pages WHERE (title ILIKE %s OR summary ILIKE %s OR slug ILIKE %s){pub_and} ORDER BY id DESC LIMIT %s",
                    (f"%{q}%", f"%{q}%", f"%{q}%", lim),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT id, slug, title, summary, is_public, updated_at FROM city_pages "
                    + ("WHERE is_public = TRUE " if pub_only else "")
                    + "ORDER BY id DESC LIMIT %s",
                    (lim,),
                ).fetchall()
            return (
                {
                    "ok": True,
                    "pages": [
                        {
                            "id": r[0],
                            "slug": r[1],
                            "title": r[2],
                            "summary": r[3],
                            "is_public": r[4],
                            "updated_at": r[5].isoformat() if r[5] else None,
                        }
                        for r in rows
                    ],
                },
                None,
            )

        if name == "update_page":
            target = _find_cms_record(conn, "city_pages", args.get("page_id"), str(args.get("title_match") or args.get("title") or ""), has_slug=True)
            if not target:
                return ({"ok": False, "error": "Page not found. Use list_pages to find the page ID or exact title."}, None)
            pg_id, _ = target
            sets = ["updated_by = %s", "updated_at = now()"]
            params_p: list = [username]
            if args.get("title"):
                sets.append("title = %s")
                params_p.append(str(args["title"]).strip())
            if "summary" in args and args["summary"] is not None:
                sets.append("summary = %s")
                params_p.append(str(args["summary"]).strip())
            if args.get("body"):
                sets.append("body = %s")
                params_p.append(str(args["body"]).strip())
            if "is_public" in args and args["is_public"] is not None:
                sets.append("is_public = %s")
                params_p.append(bool(args["is_public"]))
            params_p.append(pg_id)
            row = conn.execute(
                f"UPDATE city_pages SET {', '.join(sets)} WHERE id = %s RETURNING id, slug, title, is_public",
                tuple(params_p),
            ).fetchone()
            return (
                {"ok": True, "page_id": row[0], "slug": row[1], "title": row[2], "is_public": row[3]},
                {"tool": name, "summary": f"Updated page '{row[2]}' ({'published' if row[3] else 'draft'})", "route": "/app/pages-manage"},
            )

        if name == "add_contractor_license":
            bname = str(args.get("business_name") or "").strip()
            lnum = str(args.get("license_number") or "").strip()
            ltype = str(args.get("license_type") or "General Contractor").strip()
            email = str(args.get("email") or "").strip()
            phone = str(args.get("phone") or "").strip()
            row = conn.execute(
                "INSERT INTO contractor_licenses (business_name, license_number, license_type, email, phone) "
                "VALUES (%s, %s, %s, %s, %s) RETURNING id",
                (bname, lnum, ltype, email, phone),
            ).fetchone()
            return (
                {"ok": True, "contractor_id": row[0], "business_name": bname, "license_number": lnum},
                {"tool": name, "summary": f"Added contractor: {bname} ({lnum})", "route": "/app/contractors"},
            )

        if name == "create_utility_bill":
            acct = str(args.get("account_number") or "").strip()
            pname = str(args.get("payer_name") or "").strip()
            addr = str(args.get("service_address") or "").strip()
            amt = str(args.get("amount_due") or "0.00").strip().lstrip("$")
            due = str(args.get("due_date") or "").strip()
            desc = str(args.get("description") or "Quarterly Utility Bill").strip()
            year = datetime.now(timezone.utc).year
            row = conn.execute(
                "INSERT INTO municipal_bills (reference_number, bill_type, account_number, payer_name, service_address, description, amount_due, due_date, created_by) "
                "VALUES ('TEMP', 'utility', %s, %s, %s, %s, %s, %s, %s) RETURNING id",
                (acct, pname, addr, desc, amt, due, username),
            ).fetchone()
            bid = row[0]
            ref = f"UTL-{year}-{bid:04d}"
            conn.execute("UPDATE municipal_bills SET reference_number = %s WHERE id = %s", (ref, bid))
            return (
                {"ok": True, "bill_id": bid, "reference_number": ref, "payer_name": pname, "amount_due": amt},
                {"tool": name, "summary": f"Created utility bill {ref} (${amt}) for {pname}", "route": "/app/utilities-manage"},
            )

        if name == "create_citation":
            pname = str(args.get("payer_name") or "").strip()
            addr = str(args.get("service_address") or "").strip()
            desc = str(args.get("description") or "").strip()
            amt = str(args.get("amount_due") or "0.00").strip().lstrip("$")
            due = str(args.get("due_date") or "").strip()
            year = datetime.now(timezone.utc).year
            row = conn.execute(
                "INSERT INTO municipal_bills (reference_number, bill_type, payer_name, service_address, description, amount_due, due_date, created_by) "
                "VALUES ('TEMP', 'citation', %s, %s, %s, %s, %s, %s) RETURNING id",
                (pname, addr, desc, amt, due, username),
            ).fetchone()
            cid = row[0]
            ref = f"CIT-{year}-{cid:04d}"
            conn.execute("UPDATE municipal_bills SET reference_number = %s WHERE id = %s", (ref, cid))
            return (
                {"ok": True, "citation_id": cid, "reference_number": ref, "payer_name": pname, "amount_due": amt},
                {"tool": name, "summary": f"Issued citation {ref} (${amt}) to {pname}", "route": "/app/citations-manage"},
            )

        if name == "toggle_module":
            mid = str(args.get("module_id") or "").strip().lower()
            en = bool(args.get("enabled", True))
            conn.execute(
                "INSERT INTO core_modules (module_id, enabled, updated_at) VALUES (%s, %s, now()) "
                "ON CONFLICT (module_id) DO UPDATE SET enabled = EXCLUDED.enabled, updated_at = now()",
                (mid, en),
            )
            return (
                {"ok": True, "module_id": mid, "enabled": en},
                {"tool": name, "summary": f"{'Enabled' if en else 'Disabled'} module '{mid}'", "route": "/app/modules"},
            )

        if name == "update_branding":
            updates = []
            params = []
            for col in ("city_title", "meeting_time", "meeting_location", "footer_text"):
                if args.get(col) is not None and str(args[col]).strip():
                    updates.append(f"{col} = %s")
                    params.append(str(args[col]).strip())
            if updates:
                conn.execute(f"UPDATE agenda_preferences SET {', '.join(updates)}, updated_at = now() WHERE id = 1", tuple(params))
            return (
                {"ok": True, "updated": list(args.keys())},
                {"tool": name, "summary": "Updated city branding/preferences", "route": "/app/preferences-general"},
            )

        if name == "get_agenda_details":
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
                        "id": ag[0],
                        "title": ag[1],
                        "body": ag[2],
                        "meeting_date": ag[3].isoformat() if ag[3] else None,
                        "meeting_time": ag[4],
                        "status": ag[5],
                        "finalized_at": ag[6].isoformat() if ag[6] else None,
                        "minutes_status": ag[7],
                        "items": [
                            {"id": it[0], "position": it[1], "section": it[2], "title": it[3], "description": (it[4] or "")[:300], "presenter": it[5], "recommended_motion": it[6]}
                            for it in items
                        ],
                    },
                },
                None,
            )

        if name == "list_backlog_todos":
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
                            "id": r[0],
                            "title": r[1],
                            "description": (r[2] or "")[:250],
                            "target_body": r[3],
                            "target_date": r[4].isoformat() if r[4] else None,
                            "status": r[5],
                            "assigned_to": r[6],
                        }
                        for r in rows
                    ],
                },
                None,
            )

        if name == "list_inspections":
            pnum = str(args.get("permit_number") or "").strip()
            res_f = str(args.get("result") or "").strip().lower()
            rows = conn.execute(
                "SELECT p.permit_number, p.property_address, i.inspection_type, i.scheduled_date, i.inspector, i.result, i.notes "
                "FROM permit_inspections i JOIN permits p ON p.id = i.permit_id "
                "WHERE (%s = '' OR UPPER(p.permit_number) = UPPER(%s)) "
                "AND (%s = '' OR LOWER(i.result) = %s) ORDER BY i.id DESC LIMIT 20",
                (pnum, pnum, res_f, res_f),
            ).fetchall()
            return (
                {
                    "ok": True,
                    "inspections": [
                        {"permit_number": r[0], "property_address": r[1], "inspection_type": r[2], "scheduled_date": r[3], "inspector": r[4], "result": r[5], "notes": (r[6] or "")[:200]}
                        for r in rows
                    ],
                },
                None,
            )

        if name == "list_work_orders":
            q = str(args.get("query") or "").strip()
            st_f = str(args.get("status") or "").strip().lower()
            like = f"%{q}%"
            rows = conn.execute(
                "SELECT work_order_number, category, location, description, priority, status, assigned_crew "
                "FROM public_works_orders "
                "WHERE (%s = '' OR work_order_number ILIKE %s OR location ILIKE %s OR description ILIKE %s OR category ILIKE %s) "
                "AND (%s = '' OR LOWER(status) = %s) ORDER BY id DESC LIMIT 15",
                (q, like, like, like, like, st_f, st_f),
            ).fetchall()
            return (
                {
                    "ok": True,
                    "work_orders": [
                        {"work_order_number": r[0], "category": r[1], "location": r[2], "description": (r[3] or "")[:250], "priority": r[4], "status": r[5], "assigned_crew": r[6]}
                        for r in rows
                    ],
                },
                None,
            )

        if name == "list_foia_requests":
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
                        {"request_number": r[0], "requester_name": r[1], "subject": r[2], "department": r[3], "status": r[4], "due_date": r[5], "assigned_to": r[6]}
                        for r in rows
                    ],
                },
                None,
            )

        if name == "list_calendar_events":
            q = str(args.get("query") or "").strip()
            from_raw = str(args.get("from_date") or "").strip()
            from_d = date.fromisoformat(from_raw) if from_raw else None
            like = f"%{q}%"
            pub_and = "" if has_permission(user, "calendar.manage") else " AND is_public = TRUE"
            if from_d is not None:
                rows = conn.execute(
                    "SELECT id, title, event_date, start_time, location, category, description "
                    "FROM calendar_events "
                    "WHERE (%s = '' OR title ILIKE %s OR location ILIKE %s OR description ILIKE %s) "
                    f"AND event_date >= %s{pub_and} ORDER BY event_date ASC, id ASC LIMIT 20",
                    (q, like, like, like, from_d),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT id, title, event_date, start_time, location, category, description "
                    "FROM calendar_events "
                    f"WHERE (%s = '' OR title ILIKE %s OR location ILIKE %s OR description ILIKE %s){pub_and} "
                    "ORDER BY event_date ASC, id ASC LIMIT 20",
                    (q, like, like, like),
                ).fetchall()
            return (
                {
                    "ok": True,
                    "events": [
                        {"id": r[0], "title": r[1], "event_date": r[2].isoformat() if r[2] else None, "start_time": r[3], "location": r[4], "category": r[5], "description": (r[6] or "")[:200]}
                        for r in rows
                    ],
                },
                None,
            )

        if name == "search_directory":
            q = str(args.get("query") or "").strip()
            like = f"%{q}%"
            dir_pub = "" if has_permission(user, "directory.manage") else " AND is_public = TRUE"
            rows = conn.execute(
                "SELECT name, title_role, department, email, phone, office_hours, is_elected "
                "FROM city_directory_entries "
                f"WHERE (%s = '' OR name ILIKE %s OR title_role ILIKE %s OR department ILIKE %s){dir_pub} "
                "ORDER BY is_elected DESC, sort_order ASC, id ASC LIMIT 20",
                (q, like, like, like),
            ).fetchall()
            return (
                {
                    "ok": True,
                    "contacts": [
                        {"name": r[0], "title_role": r[1], "department": r[2], "email": r[3], "phone": r[4], "office_hours": r[5], "is_elected": r[6]}
                        for r in rows
                    ],
                },
                None,
            )

        if name == "list_forms":
            q = str(args.get("query") or "").strip()
            like = f"%{q}%"
            is_mgr = has_permission(user, "forms.manage")
            pub_and = "" if is_mgr else " AND is_public = TRUE"
            rows = conn.execute(
                "SELECT id, slug, title, form_kind, description, fields, allow_anonymous, closes_at, is_public, forward_emails "
                "FROM city_forms "
                f"WHERE (%s = '' OR title ILIKE %s OR description ILIKE %s){pub_and} "
                "ORDER BY sort_order ASC, id ASC LIMIT 20",
                (q, like, like),
            ).fetchall()
            forms_out = []
            for r in rows:
                item = {
                    "id": r[0],
                    "slug": r[1],
                    "title": r[2],
                    "kind": r[3],
                    "description": (r[4] or "")[:500],
                    "fields": list(r[5]) if isinstance(r[5], list) else [],
                    "allow_anonymous": bool(r[6]),
                    "closes_at": r[7].isoformat() if r[7] else None,
                    "is_public": bool(r[8]),
                }
                if is_mgr:
                    item["forward_emails"] = r[9] or ""
                forms_out.append(item)
            return (
                {"ok": True, "forms": forms_out},
                None,
            )

        if name == "list_contractor_licenses":
            q = str(args.get("query") or "").strip()
            st_f = str(args.get("status") or "").strip().lower()
            like = f"%{q}%"
            rows = conn.execute(
                "SELECT license_number, business_name, license_type, contact_name, email, phone, license_expires_at, status "
                "FROM contractor_licenses "
                "WHERE (%s = '' OR business_name ILIKE %s OR license_number ILIKE %s OR license_type ILIKE %s) "
                "AND (%s = '' OR LOWER(status) = %s) ORDER BY id DESC LIMIT 20",
                (q, like, like, like, st_f, st_f),
            ).fetchall()
            return (
                {
                    "ok": True,
                    "contractors": [
                        {"license_number": r[0], "business_name": r[1], "license_type": r[2], "contact_name": r[3], "email": r[4], "phone": r[5], "expires_at": r[6].isoformat() if r[6] else None, "status": r[7]}
                        for r in rows
                    ],
                },
                None,
            )

        if name == "list_utility_bills":
            q = str(args.get("query") or "").strip()
            st_f = str(args.get("payment_status") or "").strip().lower()
            like = f"%{q}%"
            rows = conn.execute(
                "SELECT reference_number, account_number, payer_name, service_address, amount_due, due_date, payment_status "
                "FROM municipal_bills WHERE bill_type = 'utility' "
                "AND (%s = '' OR reference_number ILIKE %s OR account_number ILIKE %s OR payer_name ILIKE %s OR service_address ILIKE %s) "
                "AND (%s = '' OR LOWER(payment_status) = %s) ORDER BY id DESC LIMIT 20",
                (q, like, like, like, like, st_f, st_f),
            ).fetchall()
            return (
                {
                    "ok": True,
                    "utility_bills": [
                        {"reference_number": r[0], "account_number": r[1], "payer_name": r[2], "service_address": r[3], "amount_due": r[4], "due_date": r[5], "payment_status": r[6]}
                        for r in rows
                    ],
                },
                None,
            )

        if name == "list_citations":
            q = str(args.get("query") or "").strip()
            st_f = str(args.get("payment_status") or "").strip().lower()
            like = f"%{q}%"
            rows = conn.execute(
                "SELECT reference_number, payer_name, service_address, description, amount_due, due_date, payment_status "
                "FROM municipal_bills WHERE bill_type = 'citation' "
                "AND (%s = '' OR reference_number ILIKE %s OR payer_name ILIKE %s OR service_address ILIKE %s OR description ILIKE %s) "
                "AND (%s = '' OR LOWER(payment_status) = %s) ORDER BY id DESC LIMIT 20",
                (q, like, like, like, like, st_f, st_f),
            ).fetchall()
            return (
                {
                    "ok": True,
                    "citations": [
                        {"reference_number": r[0], "payer_name": r[1], "service_address": r[2], "description": (r[3] or "")[:200], "amount_due": r[4], "due_date": r[5], "payment_status": r[6]}
                        for r in rows
                    ],
                },
                None,
            )

        if name == "list_compliance_programs":
            q = str(args.get("query") or "").strip()
            ptype = str(args.get("program_type") or "").strip()
            st_f = str(args.get("status") or "").strip().lower()
            terms = _extract_search_terms(q)
            where_parts = []
            params: list = []
            if terms:
                term_clauses = " AND ".join(
                    "(property_address ILIKE %s OR parcel_id ILIKE %s OR owner_name ILIKE %s OR certificate_number ILIKE %s OR program_type ILIKE %s)"
                    for _ in terms
                )
                where_parts.append(f"({term_clauses})")
                for t in terms:
                    like = f"%{t}%"
                    params.extend([like, like, like, like, like])
            if ptype:
                where_parts.append("program_type ILIKE %s")
                params.append(f"%{ptype}%")
            if st_f:
                where_parts.append("LOWER(status) = %s")
                params.append(st_f)
            where_sql = ("WHERE " + " AND ".join(where_parts)) if where_parts else ""
            rows = conn.execute(
                f"SELECT id, program_type, property_address, parcel_id, unit_count, owner_name, local_agent_name, "
                f"cycle_months, last_inspected_date, next_inspection_date, last_result, inspector, certificate_number, status, notes "
                f"FROM recurring_compliance_programs {where_sql} ORDER BY next_inspection_date ASC NULLS LAST, id DESC LIMIT 20",
                tuple(params),
            ).fetchall()
            return (
                {
                    "ok": True,
                    "compliance_programs": [
                        {
                            "id": r[0],
                            "program_type": r[1],
                            "property_address": r[2],
                            "parcel_id": r[3],
                            "unit_count": r[4],
                            "owner_name": r[5],
                            "local_agent_name": r[6],
                            "cycle_months": r[7],
                            "last_inspected_date": r[8].isoformat() if r[8] else None,
                            "next_inspection_date": r[9].isoformat() if r[9] else None,
                            "last_result": r[10],
                            "inspector": r[11],
                            "certificate_number": r[12],
                            "status": r[13],
                            "notes": (r[14] or "")[:300],
                        }
                        for r in rows
                    ],
                },
                None,
            )

        if name == "list_facility_reservations":
            q = str(args.get("query") or "").strip()
            st_f = str(args.get("status") or "").strip().lower()
            like = f"%{q}%"
            rows = conn.execute(
                "SELECT reservation_number, facility_name, event_date, start_time, end_time, event_title, requester_name, status, payment_status, fee_amount "
                "FROM facility_reservations "
                "WHERE (%s = '' OR reservation_number ILIKE %s OR facility_name ILIKE %s OR event_title ILIKE %s OR requester_name ILIKE %s) "
                "AND (%s = '' OR LOWER(status) = %s) ORDER BY event_date DESC, id DESC LIMIT 20",
                (q, like, like, like, like, st_f, st_f),
            ).fetchall()
            return (
                {
                    "ok": True,
                    "reservations": [
                        {
                            "reservation_number": r[0],
                            "facility_name": r[1],
                            "event_date": r[2].isoformat() if r[2] else None,
                            "start_time": r[3],
                            "end_time": r[4],
                            "event_title": r[5],
                            "requester_name": r[6],
                            "status": r[7],
                            "payment_status": r[8],
                            "fee_amount": r[9],
                        }
                        for r in rows
                    ],
                },
                None,
            )

        if name == "list_facilities":
            rows = conn.execute(
                "SELECT id, name, description, daily_fee, hourly_fee, capacity, is_active "
                "FROM reservable_facilities WHERE is_active = TRUE ORDER BY sort_order ASC, id ASC"
            ).fetchall()
            return (
                {
                    "ok": True,
                    "facilities": [
                        {
                            "id": r[0],
                            "name": r[1],
                            "description": (r[2] or "")[:200],
                            "daily_fee": r[3],
                            "hourly_fee": r[4],
                            "capacity": r[5],
                        }
                        for r in rows
                    ],
                },
                None,
            )

        if name == "create_facility":
            fac_name = str(args.get("name") or "").strip()
            if not fac_name:
                return {"ok": False, "error": "Facility name is required"}, None
            desc = str(args.get("description") or "").strip()
            dfee = str(args.get("daily_fee") or "$0.00").strip() or "$0.00"
            hfee = str(args.get("hourly_fee") or "").strip()
            cap = str(args.get("capacity") or "").strip()
            existing = conn.execute("SELECT id, name FROM reservable_facilities WHERE LOWER(name) = LOWER(%s)", (fac_name,)).fetchone()
            if existing:
                conn.execute("UPDATE reservable_facilities SET is_active = TRUE WHERE id = %s", (existing[0],))
                return (
                    {"ok": True, "facility_id": existing[0], "name": existing[1]},
                    {"tool": name, "summary": f"Activated facility '{existing[1]}'", "route": "/app/preferences-calendar"},
                )
            row = conn.execute(
                "INSERT INTO reservable_facilities (name, description, daily_fee, hourly_fee, capacity, is_active) "
                "VALUES (%s, %s, %s, %s, %s, TRUE) RETURNING id",
                (fac_name, desc, dfee, hfee, cap),
            ).fetchone()
            return (
                {"ok": True, "facility_id": row[0], "name": fac_name},
                {"tool": name, "summary": f"Created reservable facility '{fac_name}'", "route": "/app/preferences-calendar"},
            )

        if name == "create_facility_reservation":
            fname_req = str(args.get("facility_name") or "").strip()
            ev_date = date.fromisoformat(str(args["event_date"]).strip())
            ev_title = str(args.get("event_title") or "Park / Facility Reservation").strip()
            req_name = str(args.get("requester_name") or username).strip() or username
            st_time = str(args.get("start_time") or "").strip()
            en_time = str(args.get("end_time") or "").strip()
            req_email = str(args.get("requester_email") or "").strip()
            req_phone = str(args.get("requester_phone") or "").strip()
            notes = str(args.get("notes") or "").strip()
            fac = _find_active_facility(conn, fname_req)
            if not fac:
                return {
                    "ok": False,
                    "error": f"Active facility matching '{fname_req}' not found. Ask the user if they would like to create it first.",
                }, None
            rental_mode = "hourly" if (st_time or en_time) else "full_day"
            fee_amt = fac[3] if (rental_mode == "hourly" and fac[3]) else fac[2]
            year = datetime.now(timezone.utc).year
            row = conn.execute(
                "INSERT INTO facility_reservations "
                "(reservation_number, facility_id, facility_name, event_date, event_title, requester_name, "
                "requester_email, requester_phone, notes, fee_amount, rental_mode, start_time, end_time, status) "
                "VALUES ('TEMP', %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'pending') RETURNING id",
                (fac[0], fac[1], ev_date, ev_title, req_name, req_email, req_phone, notes, fee_amt, rental_mode, st_time, en_time),
            ).fetchone()
            rid = row[0]
            rnum = f"RES-{year}-{rid:04d}"
            conn.execute("UPDATE facility_reservations SET reservation_number = %s WHERE id = %s", (rnum, rid))
            return (
                {"ok": True, "reservation_id": rid, "reservation_number": rnum, "facility_name": fac[1], "event_date": ev_date.isoformat(), "status": "pending"},
                {"tool": name, "summary": f"Created reservation request {rnum} for {fac[1]} on {ev_date.isoformat()}", "route": "/app/calendar-manage"},
            )

        ext_res = execute_ext_tool(conn, name, args, user)
        if ext_res is not None:
            return ext_res

    return {"ok": False, "error": f"Unknown tool: {name}"}, None

