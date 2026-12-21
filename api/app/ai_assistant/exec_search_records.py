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
import logging
import secrets

from psycopg import sql

from ..auth import has_permission
from ..blog_utils import validate_optional_email
from ..civic_time import CITY_TODAY_SQL, city_today
from ..registry import is_public_card_enabled
from .declarations import *  # noqa: F401,F403
from .tool_helpers import *  # noqa: F401,F403
from .tool_helpers import _extract_document_text, _read_storage_object_limited, _wrap_untrusted

logger = logging.getLogger(__name__)


def _read_record_file_from_storage(fid: int, fname_doc: str, ctype: str, obj_key: str) -> tuple[dict, None]:
    from ..agendas import _bucket
    from ..storage import get_storage_client

    bucket = _bucket()
    try:
        obj = get_storage_client().get_object(bucket, obj_key)
        try:
            data = _read_storage_object_limited(obj)
        finally:
            obj.close()
            obj.release_conn()
        text, truncated = _extract_document_text(fname_doc, ctype, data)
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
            "text": _wrap_untrusted(text),
            "truncated": truncated,
        },
        None,
    )


def read_record_file_tool(args: dict, user: dict) -> tuple[dict, None]:
    from ..db import pool

    fid = int(args.get("file_id"))
    pub_only = not has_permission(user, "records.manage")
    pub_vis_d = " AND d.is_public = TRUE AND NOT (d.auto_unpublish_on_expire = TRUE AND d.expiration_date <> '' AND d.expiration_date < %s)"
    with pool.connection() as conn:
        frow = conn.execute(
            "SELECT f.filename, f.content_type, f.object_key "
            "FROM repository_files f "
            "JOIN repository_documents d ON d.id = f.document_id "
            "WHERE f.id = %s" + (pub_vis_d if pub_only else ""),
            (fid, city_today(conn).isoformat()) if pub_only else (fid,),
        ).fetchone()
    if not frow:
        return ({"ok": False, "error": f"File id {fid} not found"}, None)
    return _read_record_file_from_storage(fid, frow[0], frow[1] or "", frow[2])


def execute_search_records_tool(conn, name: str, args: dict, user: dict, username: str) -> tuple[dict, dict | None] | None:
    if name == "search_records":
        q = str(args.get("query") or "").strip()
        terms = _extract_search_terms(q)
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
                (r[0],),
            ).fetchall()
            records.append({
                "id": r[0],
                "doc_number": r[1],
                "category": r[2],
                "title": _wrap_untrusted(r[3]),
                "notes": "" if pub_only else _wrap_untrusted((r[4] or "")[:500]),
                "tags": r[5] or "",
                "is_public": r[6],
                "files": [
                    {"file_id": f[0], "filename": f[1], "content_type": f[2], "size_bytes": f[3]}
                    for f in files
                ],
            })
        return ({"ok": True, "records": records}, None)

    _PUBLISHED_ANCESTORS_SQL = (
        "NOT EXISTS ("
        "WITH RECURSIVE anc(id, parent_id, is_published, depth) AS ("
        "  SELECT p0.id, p0.parent_id, p0.is_published, 1 "
        "  FROM code_sections p0 WHERE p0.id = s.parent_id "
        "  UNION ALL "
        "  SELECT p1.id, p1.parent_id, p1.is_published, anc.depth + 1 "
        "  FROM code_sections p1 JOIN anc ON p1.id = anc.parent_id "
        "  WHERE anc.depth < 32"
        ") SELECT 1 FROM anc WHERE anc.is_published = FALSE)"
    )

    if name == "search_city_code":
        q = str(args.get("query") or "").strip()
        terms = _extract_search_terms(q)
        pub_code_clause = (
            sql.SQL("")
            if has_permission(user, "codification.manage")
            else sql.SQL(f"s.is_published = TRUE AND COALESCE(c.is_published, TRUE) = TRUE AND {_PUBLISHED_ANCESTORS_SQL}")
        )
        if not terms:
            where_sql = (sql.SQL("WHERE ") + pub_code_clause + sql.SQL(" ")) if pub_code_clause else sql.SQL("")
            rows = conn.execute(
                sql.SQL(
                    "SELECT s.section_number, s.title, s.body, c.title, p.section_number, p.title "
                    "FROM code_sections s "
                    "LEFT JOIN code_chapters c ON c.id = s.chapter_id "
                    "LEFT JOIN code_sections p ON p.id = s.parent_id "
                    "{}ORDER BY s.sort_order ASC, s.id ASC LIMIT 10"
                ).format(where_sql)
            ).fetchall()
            index_rows = [(r[0], r[1], r[3]) for r in rows]
        else:
            # Score title/section matches higher than body-only matches; ignore hyphens (e.g. nonconforming vs non-conforming)
            score_parts: list[sql.Composable] = []
            score_params: list = []
            where_parts: list[sql.Composable] = []
            where_params: list = []
            for t in terms:
                like_nh = f"%{t.replace('-', '')}%"
                where_parts.append(
                    sql.SQL(
                        "(REPLACE(s.section_number, '-', '') ILIKE %s "
                        "OR REPLACE(s.title, '-', '') ILIKE %s "
                        "OR REPLACE(s.body, '-', '') ILIKE %s)"
                    )
                )
                where_params.extend([like_nh, like_nh, like_nh])
                score_parts.append(
                    sql.SQL(
                        "(CASE "
                        "WHEN REPLACE(s.section_number, '-', '') ILIKE %s THEN 5 "
                        "WHEN REPLACE(s.title, '-', '') ILIKE %s THEN 3 "
                        "WHEN REPLACE(s.body, '-', '') ILIKE %s THEN 1 "
                        "ELSE 0 END)"
                    )
                )
                score_params.extend([like_nh, like_nh, like_nh])
            score_expr = sql.SQL(" + ").join(score_parts)
            where_expr = sql.SQL(" OR ").join(where_parts)
            full_where = sql.SQL("({}) AND {}").format(where_expr, pub_code_clause) if pub_code_clause else where_expr
            rows = conn.execute(
                sql.SQL(
                    "SELECT s.section_number, s.title, s.body, c.title, p.section_number, p.title, ({}) AS score "
                    "FROM code_sections s "
                    "LEFT JOIN code_chapters c ON c.id = s.chapter_id "
                    "LEFT JOIN code_sections p ON p.id = s.parent_id "
                    "WHERE {} "
                    "ORDER BY score DESC, s.sort_order ASC, s.id ASC LIMIT 12"
                ).format(score_expr, full_where),
                tuple(score_params + where_params),
            ).fetchall()
            index_rows = conn.execute(
                sql.SQL(
                    "SELECT s.section_number, s.title, c.title "
                    "FROM code_sections s "
                    "LEFT JOIN code_chapters c ON c.id = s.chapter_id "
                    "WHERE {} "
                    "ORDER BY s.sort_order ASC, s.id ASC LIMIT 30"
                ).format(full_where),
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
        pub_code_and = (
            ""
            if has_permission(user, "codification.manage")
            else f" AND s.is_published = TRUE AND COALESCE(c.is_published, TRUE) = TRUE AND {_PUBLISHED_ANCESTORS_SQL}"
        )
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
        is_public_user = user.get("role") == "public"
        like_clauses_pages = sql.SQL(" OR ").join(sql.SQL("(title ILIKE %s OR summary ILIKE %s OR body ILIKE %s)") for _ in terms)
        p_params = [f"%{t}%" for t in terms for _ in range(3)]
        pages_pub = sql.SQL("") if has_permission(user, "pages.manage") else sql.SQL(" AND is_public = TRUE")
        if is_public_user and not is_public_card_enabled("pages"):
            pages = []
        else:
            pages = conn.execute(
                sql.SQL("SELECT slug, title, summary, body FROM city_pages WHERE ({}){} ORDER BY sort_order ASC LIMIT 5").format(
                    like_clauses_pages, pages_pub
                ),
                tuple(p_params),
            ).fetchall()
        like_clauses_faqs = sql.SQL(" OR ").join(sql.SQL("(question ILIKE %s OR answer ILIKE %s)") for _ in terms)
        f_params = [f"%{t}%" for t in terms for _ in range(2)]
        faqs_pub = sql.SQL("") if has_permission(user, "directory.manage") else sql.SQL(" AND is_public = TRUE")
        if is_public_user and not is_public_card_enabled("directory"):
            faqs = []
        else:
            faqs = conn.execute(
                sql.SQL("SELECT question, answer FROM city_faqs WHERE ({}){} ORDER BY sort_order ASC LIMIT 5").format(
                    like_clauses_faqs, faqs_pub
                ),
                tuple(f_params),
            ).fetchall()
        like_clauses_notices = sql.SQL(" OR ").join(sql.SQL("(title ILIKE %s OR summary ILIKE %s OR body ILIKE %s)") for _ in terms)
        notices_pub = (
            sql.SQL("")
            if has_permission(user, "notices.manage")
            else sql.SQL(f" AND is_published = TRUE AND publish_at <= now() AND (expires_at IS NULL OR expires_at >= {CITY_TODAY_SQL})")
        )
        if is_public_user and not is_public_card_enabled("notices"):
            notices = []
        else:
            notices = conn.execute(
                sql.SQL("SELECT id, title, summary, body FROM city_notices WHERE ({}){} ORDER BY id DESC LIMIT 5").format(
                    like_clauses_notices, notices_pub
                ),
                tuple(p_params),
            ).fetchall()
        like_clauses_blog = sql.SQL(" OR ").join(sql.SQL("(title ILIKE %s OR lead_in ILIKE %s OR body ILIKE %s)") for _ in terms)
        blog_pub = (
            sql.SQL("")
            if has_permission(user, "blog.manage")
            else sql.SQL(f" AND is_published = TRUE AND publish_at <= now() AND (expires_at IS NULL OR expires_at >= {CITY_TODAY_SQL}) AND category_id IN (SELECT id FROM blog_categories WHERE is_public = TRUE)")
        )
        if is_public_user and not is_public_card_enabled("blog"):
            posts = []
        else:
            posts = conn.execute(
                sql.SQL("SELECT slug, title, lead_in, body FROM blog_posts WHERE ({}){} ORDER BY id DESC LIMIT 5").format(
                    like_clauses_blog, blog_pub
                ),
                tuple(p_params),
            ).fetchall()
        return (
            {
                "ok": True,
                "portal_links": {
                    "directory": "/directory",
                    "calendar": "/calendar",
                    "agendas": "/agendas",
                    "code": "/code",
                    "permits": "/permits",
                    "complaints": "/complaints",
                    "notices": "/notices",
                    "blog": "/blog",
                    "gallery": "/gallery",
                },
                "pages": [{"slug": r[0], "title": r[1], "url": f"/pages/{r[0]}", "summary": r[2], "body": (r[3] or "")[:1500]} for r in pages],
                "faqs": [{"question": r[0], "answer": (r[1] or "")[:1000], "url": "/directory"} for r in faqs],
                "notices": [{"id": r[0], "title": r[1], "url": f"/notices/{r[0]}", "summary": r[2], "body": (r[3] or "")[:1000]} for r in notices],
                "blog_posts": [{"slug": r[0], "title": r[1], "url": f"/blog/{r[0]}", "lead_in": r[2], "body": (r[3] or "")[:1000]} for r in posts],
            },
            None,
        )

    if name == "create_directory_entry":
        entry_name = str(args.get("name") or "").strip()
        role = str(args.get("title_role") or "").strip()
        dept = str(args.get("department") or "").strip()
        try:
            email = validate_optional_email(str(args.get("email") or ""))
        except ValueError:
            return ({"ok": False, "error": "Please enter a valid email address"}, None)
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
        pub_and = sql.SQL(" AND is_public = TRUE") if pub_only else sql.SQL("")
        if q:
            rows = conn.execute(
                sql.SQL("SELECT id, slug, title, summary, is_public, updated_at FROM city_pages WHERE (title ILIKE %s OR summary ILIKE %s OR slug ILIKE %s){} ORDER BY id DESC LIMIT %s").format(pub_and),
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
        sets: list[sql.Composable] = [sql.SQL("updated_by = %s"), sql.SQL("updated_at = now()")]
        params_p: list = [username]
        if args.get("title"):
            sets.append(sql.SQL("title = %s"))
            params_p.append(str(args["title"]).strip())
        if "summary" in args and args["summary"] is not None:
            sets.append(sql.SQL("summary = %s"))
            params_p.append(str(args["summary"]).strip())
        if args.get("body"):
            sets.append(sql.SQL("body = %s"))
            params_p.append(str(args["body"]).strip())
        if "is_public" in args and args["is_public"] is not None:
            sets.append(sql.SQL("is_public = %s"))
            params_p.append(bool(args["is_public"]))
        params_p.append(pg_id)
        row = conn.execute(
            sql.SQL("UPDATE city_pages SET {} WHERE id = %s RETURNING id, slug, title, is_public").format(
                sql.SQL(", ").join(sets)
            ),
            tuple(params_p),
        ).fetchone()
        return (
            {"ok": True, "page_id": row[0], "slug": row[1], "title": row[2], "is_public": row[3]},
            {"tool": name, "summary": f"Updated page '{row[2]}' ({'published' if row[3] else 'draft'})", "route": "/app/pages-manage"},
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
                    {"request_number": r[0], "requester_name": _wrap_untrusted(r[1]), "subject": _wrap_untrusted(r[2]), "department": r[3], "status": r[4], "due_date": r[5], "assigned_to": r[6]}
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
        pub_and = "" if is_mgr else f" AND is_public = TRUE AND (closes_at IS NULL OR closes_at >= {CITY_TODAY_SQL})"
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
                        "event_title": _wrap_untrusted(r[5]),
                        "requester_name": _wrap_untrusted(r[6]),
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
        from fastapi import HTTPException
        from ..calendar_mod import _compute_reservation_fee, _find_reservation_conflict, _parse_hhmm_minutes
        fname_req = str(args.get("facility_name") or "").strip()
        ev_date = date.fromisoformat(str(args["event_date"]).strip())
        if ev_date < city_today(conn):
            return {"ok": False, "error": "Reservation date cannot be in the past."}, None
        ev_title = str(args.get("event_title") or "Park / Facility Reservation").strip()
        req_name = str(args.get("requester_name") or username).strip() or username
        st_time = str(args.get("start_time") or "").strip()
        en_time = str(args.get("end_time") or "").strip()
        try:
            req_email = validate_optional_email(str(args.get("requester_email") or ""))
        except ValueError:
            return ({"ok": False, "error": "Please enter a valid requester email address"}, None)
        req_phone = str(args.get("requester_phone") or "").strip()
        notes = str(args.get("notes") or "").strip()
        fac = _find_active_facility(conn, fname_req)
        if not fac:
            return {
                "ok": False,
                "error": f"Active facility matching '{fname_req}' not found. Ask the user if they would like to create it first.",
            }, None
        rental_mode = "hourly" if (st_time or en_time) else "full_day"
        st_min = 0
        en_min = 0
        if rental_mode == "hourly":
            if not (fac[3] or "").strip():
                return {"ok": False, "error": f"{fac[1]} is only available for full-day rentals."}, None
            if not st_time or not en_time:
                return {"ok": False, "error": "Both start_time and end_time (HH:MM) are required for hourly rentals."}, None
            try:
                st_min = _parse_hhmm_minutes(st_time, "Start time")
                en_min = _parse_hhmm_minutes(en_time, "End time")
            except HTTPException as exc:
                return {"ok": False, "error": str(exc.detail)}, None
            if en_min <= st_min:
                return {"ok": False, "error": "End time must be after start time."}, None
            st_time = f"{st_min // 60:02d}:{st_min % 60:02d}"
            en_time = f"{en_min // 60:02d}:{en_min % 60:02d}"
        conn.execute("SELECT id FROM reservable_facilities WHERE id = %s FOR UPDATE", (fac[0],))
        conflict = _find_reservation_conflict(
            conn, fac[0], ev_date, rental_mode, st_time, en_time, include_pending=True
        )
        if conflict:
            return {"ok": False, "error": f"Cannot reserve: {fac[1]} {conflict[1]}"}, None
        deposit = (fac[4] if len(fac) > 4 else "") or ""
        fee_amt = _compute_reservation_fee(rental_mode, st_min, en_min, fac[2] or "", fac[3] or "", deposit)
        year = datetime.now(timezone.utc).year
        temp_num = f"RES-{year}-{secrets.token_hex(6).upper()}"
        row = conn.execute(
            "INSERT INTO facility_reservations "
            "(reservation_number, facility_id, facility_name, event_date, event_title, requester_name, "
            "requester_email, requester_phone, notes, fee_amount, rental_mode, start_time, end_time, status) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'pending') RETURNING id",
            (temp_num, fac[0], fac[1], ev_date, ev_title, req_name, req_email, req_phone, notes, fee_amt, rental_mode, st_time, en_time),
        ).fetchone()
        rid = row[0]
        rnum = f"RES-{year}-{rid:04d}-{secrets.token_hex(4).upper()}"
        conn.execute("UPDATE facility_reservations SET reservation_number = %s WHERE id = %s", (rnum, rid))
        return (
            {"ok": True, "reservation_id": rid, "reservation_number": rnum, "facility_name": fac[1], "event_date": ev_date.isoformat(), "status": "pending"},
            {"tool": name, "summary": f"Created reservation request {rnum} for {fac[1]} on {ev_date.isoformat()}", "route": "/app/calendar-manage"},
        )


    return None
