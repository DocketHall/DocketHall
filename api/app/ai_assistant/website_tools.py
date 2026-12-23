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

"""Assistant tools for the public website: notices, posts, pages, FAQs, directory and forms."""
from __future__ import annotations

import json
from psycopg import sql

from ..auth.roles import has_permission
from ..civic_time import CITY_TODAY_SQL
from .tool_helpers import (
    _extract_search_terms,
    _find_cms_record,
)
from ..untrusted_text import wrap_untrusted
from ..tool_call import ToolCall, ToolHandler, ToolResult
from .. import audit
from ..auth import config as auth_config, roles as auth_roles
from ..blog_utils import validate_optional_email
from ..registry import is_public_card_enabled
from ..slugs import slugify
from ..dates import parse_optional_date
from ..forms import _clean_fields, normalize_forward_emails


def _list_notices(call: ToolCall) -> ToolResult:
    conn, args, user = call.conn, call.args, call.user
    lim = max(1, min(int(args.get("limit") or 10), 25))
    q = str(args.get("search") or "").strip()
    st = str(args.get("status") or "all").strip().lower()
    clauses = [sql.SQL("1=1")]
    params: list = []
    if not has_permission(user, "notices.manage"):
        clauses.append(
            sql.SQL(
                "is_published = TRUE AND publish_at <= now() "
                f"AND (expires_at IS NULL OR expires_at >= {CITY_TODAY_SQL})"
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


def _list_blog_posts(call: ToolCall) -> ToolResult:
    conn, args, user = call.conn, call.args, call.user
    lim = max(1, min(int(args.get("limit") or 10), 25))
    q = str(args.get("search") or "").strip()
    st = str(args.get("status") or "all").strip().lower()
    params_b: list = []
    clauses_b: list[sql.Composable] = [sql.SQL("1=1")]
    if not has_permission(user, "blog.manage"):
        clauses_b.append(
            sql.SQL(
                "is_published = TRUE AND publish_at <= now() "
                f"AND (expires_at IS NULL OR expires_at >= {CITY_TODAY_SQL}) "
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


def _update_urgent_alert(call: ToolCall) -> ToolResult:
    conn, name, args = call.conn, call.name, call.args
    if auth_config.is_demo_mode():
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


def _search_portal_info(call: ToolCall) -> ToolResult:
    conn, args, user = call.conn, call.args, call.user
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
                "reservations": "/reserve",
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


def _create_directory_entry(call: ToolCall) -> ToolResult:
    conn, name, args = call.conn, call.name, call.args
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
        "INSERT INTO city_directory_entries (name, title_role, department, email, phone, is_elected, is_public) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (entry_name, role, dept, email, phone, elected, bool(args.get("is_public"))),
    ).fetchone()
    return (
        {"ok": True, "entry_id": row[0], "name": entry_name},
        {"tool": name, "summary": f"Added directory contact: {entry_name}", "route": "/app/directory-manage"},
    )


def _create_faq(call: ToolCall) -> ToolResult:
    conn, name, args = call.conn, call.name, call.args
    q = str(args.get("question") or "").strip()
    a = str(args.get("answer") or "").strip()
    cat = str(args.get("category") or "General").strip()
    row = conn.execute(
        "INSERT INTO city_faqs (question, answer, category, is_public) VALUES (%s, %s, %s, %s) RETURNING id",
        (q, a, cat, bool(args.get("is_public"))),
    ).fetchone()
    return (
        {"ok": True, "faq_id": row[0], "question": q},
        {"tool": name, "summary": f"Added FAQ: {q[:60]}", "route": "/app/directory-manage"},
    )


def _create_page(call: ToolCall) -> ToolResult:
    conn, name, args, username = call.conn, call.name, call.args, call.username
    title = str(args.get("title") or "").strip()
    summary = str(args.get("summary") or "").strip()
    body_txt = str(args.get("body") or "").strip()
    is_pub = bool(args.get("is_public"))
    slug = slugify(title, "page", 80)
    existing = conn.execute(
        "SELECT id, is_public, slug FROM city_pages WHERE slug = %s OR LOWER(trim(title)) = LOWER(%s) ORDER BY id DESC LIMIT 1",
        (slug, title),
    ).fetchone()
    if existing:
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


def _list_pages(call: ToolCall) -> ToolResult:
    conn, args, user = call.conn, call.args, call.user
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


def _update_page(call: ToolCall) -> ToolResult:
    conn, name, args, username = call.conn, call.name, call.args, call.username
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


def _search_directory(call: ToolCall) -> ToolResult:
    conn, args, user = call.conn, call.args, call.user
    q = str(args.get("query") or "").strip()
    like = f"%{q}%"
    dir_pub = "" if has_permission(user, "directory.manage") else " AND is_public = TRUE"
    rows = conn.execute(
        "SELECT name, title_role, department, email, phone, office_hours, is_elected, id "
        "FROM city_directory_entries "
        f"WHERE (%s = '' OR name ILIKE %s OR title_role ILIKE %s OR department ILIKE %s){dir_pub} "
        "ORDER BY is_elected DESC, sort_order ASC, id ASC LIMIT 20",
        (q, like, like, like),
    ).fetchall()
    return (
        {
            "ok": True,
            "contacts": [
                {"id": r[7], "name": r[0], "title_role": r[1], "department": r[2], "email": r[3], "phone": r[4], "office_hours": r[5], "is_elected": r[6]}
                for r in rows
            ],
        },
        None,
    )


def _list_forms(call: ToolCall) -> ToolResult:
    conn, args, user = call.conn, call.args, call.user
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


def _update_directory_entry(call: ToolCall) -> ToolResult:
    conn, name, args, username = call.conn, call.name, call.args, call.username
    eid = args.get("entry_id")
    nmatch = str(args.get("name_match") or "").strip()
    where = sql.SQL("id = %s") if eid is not None else sql.SQL("LOWER(trim(name)) = LOWER(%s)")
    key_val = int(eid) if eid is not None else nmatch
    sets: list[sql.Composable] = []
    params: list = []
    if args.get("email") is not None:
        try:
            clean_email = validate_optional_email(str(args["email"]))
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}, None
        sets.append(sql.SQL("email = %s"))
        params.append(clean_email)
    for k in ("title_role", "department", "phone", "office_hours"):
        if args.get(k) is not None:
            sets.append(sql.SQL("{} = %s").format(sql.Identifier(k)))
            params.append(str(args[k]).strip())
    if args.get("is_public") is not None:
        sets.append(sql.SQL("is_public = %s"))
        params.append(bool(args["is_public"]))
    if not sets:
        return {"ok": False, "error": "No fields provided"}, None
    matches = conn.execute(
        sql.SQL("SELECT id FROM city_directory_entries WHERE {} LIMIT 2").format(where), (key_val,)
    ).fetchall()
    if len(matches) > 1:
        return {"ok": False, "error": f"Several directory contacts are named '{nmatch}'; specify entry_id"}, None
    params.append(key_val)
    row = conn.execute(
        sql.SQL("UPDATE city_directory_entries SET {} WHERE {} RETURNING id, name").format(
            sql.SQL(", ").join(sets), where
        ),
        tuple(params),
    ).fetchone()
    if not row:
        return {"ok": False, "error": "Directory contact not found"}, None
    audit.record_audit(username, "directory.updated", "city_directory_entries", row[0], f"Updated directory contact '{row[1]}' via AI assistant", conn=conn)
    return (
        {"ok": True, "entry_id": row[0], "name": row[1]},
        {"tool": name, "summary": f"Updated directory contact '{row[1]}'", "route": "/app/directory-manage"},
    )


def _list_faqs(call: ToolCall) -> ToolResult:
    conn, args, user = call.conn, call.args, call.user
    lim = max(1, min(int(args.get("limit") or 15), 30))
    q = str(args.get("search") or "").strip()
    is_mgr = auth_roles.has_permission(user, "directory.manage")
    if q:
        where = (
            sql.SQL("(question ILIKE %s OR answer ILIKE %s)")
            if is_mgr
            else sql.SQL("(question ILIKE %s OR answer ILIKE %s) AND is_public = TRUE")
        )
        rows = conn.execute(
            sql.SQL("SELECT id, question, answer, category, is_public FROM city_faqs WHERE {} ORDER BY sort_order ASC, id ASC LIMIT %s").format(where),
            (f"%{q}%", f"%{q}%", lim),
        ).fetchall()
    else:
        where = sql.SQL("") if is_mgr else sql.SQL("WHERE is_public = TRUE ")
        rows = conn.execute(
            sql.SQL("SELECT id, question, answer, category, is_public FROM city_faqs {}ORDER BY sort_order ASC, id ASC LIMIT %s").format(where),
            (lim,),
        ).fetchall()
    return (
        {"ok": True, "faqs": [{"id": r[0], "question": r[1], "answer": r[2], "category": r[3], "is_public": r[4]} for r in rows]},
        None,
    )


def _update_faq(call: ToolCall) -> ToolResult:
    conn, name, args, username = call.conn, call.name, call.args, call.username
    fid = int(args["faq_id"])
    sets: list[sql.Composable] = [sql.SQL("updated_at = now()")]
    params = []
    for k in ("question", "answer", "category"):
        if args.get(k) is not None:
            sets.append(sql.SQL("{} = %s").format(sql.Identifier(k)))
            params.append(str(args[k]).strip())
    if args.get("is_public") is not None:
        sets.append(sql.SQL("is_public = %s"))
        params.append(bool(args["is_public"]))
    params.append(fid)
    row = conn.execute(
        sql.SQL("UPDATE city_faqs SET {} WHERE id = %s RETURNING id, question").format(
            sql.SQL(", ").join(sets)
        ),
        tuple(params),
    ).fetchone()
    if not row:
        return {"ok": False, "error": f"FAQ #{fid} not found"}, None
    audit.record_audit(username, "faq.updated", "city_faqs", row[0], f"Updated FAQ #{row[0]} via AI assistant", conn=conn)
    return (
        {"ok": True, "faq_id": row[0], "question": row[1]},
        {"tool": name, "summary": f"Updated FAQ #{row[0]}", "route": "/app/directory-manage"},
    )


def _list_form_submissions(call: ToolCall) -> ToolResult:
    conn, args = call.conn, call.args
    fid = int(args["form_id"])
    lim = max(1, min(int(args.get("limit") or 15), 30))
    rows = conn.execute(
        "SELECT id, submitter_name, submitter_email, responses, status, created_at FROM city_form_submissions WHERE form_id = %s ORDER BY id DESC LIMIT %s",
        (fid, lim),
    ).fetchall()
    return (
        {"ok": True, "submissions": [{"id": r[0], "submitter_name": wrap_untrusted(r[1]), "submitter_email": wrap_untrusted(r[2]), "responses": wrap_untrusted(json.dumps(r[3])) if r[3] is not None else "", "status": r[4], "created_at": r[5].isoformat() if r[5] else None} for r in rows]},
        None,
    )


def _form_changes(args: dict) -> tuple[list, list] | str:
    """The SET clauses and values for ``update_form``, or why they were refused."""
    sets = [sql.SQL("updated_at = now()")]
    params = []
    for k in ("title", "description"):
        if args.get(k) is not None:
            sets.append(sql.SQL("{} = %s").format(sql.Identifier(k)))
            params.append(str(args[k]).strip())
    if args.get("forward_emails") is not None:
        try:
            clean_fwd = normalize_forward_emails(str(args["forward_emails"]))
        except ValueError as exc:
            return str(exc)
        sets.append(sql.SQL("forward_emails = %s"))
        params.append(clean_fwd)
    if args.get("fields") is not None:
        cleaned = _clean_fields(list(args["fields"]))
        sets.append(sql.SQL("fields = %s::jsonb"))
        params.append(json.dumps(cleaned))
    for k in ("allow_anonymous", "is_public"):
        if args.get(k) is not None:
            sets.append(sql.SQL("{} = %s").format(sql.Identifier(k)))
            params.append(bool(args[k]))
    if args.get("closes_at") is not None:
        raw_c = str(args["closes_at"]).strip()
        sets.append(sql.SQL("closes_at = %s"))
        params.append(parse_optional_date(raw_c) if raw_c else None)
    return sets, params


def _update_form(call: ToolCall) -> ToolResult:
    conn, name, args, username = call.conn, call.name, call.args, call.username
    fid = args.get("form_id")
    fslug = str(args.get("slug") or "").strip()
    if fid is None and not fslug:
        return {"ok": False, "error": "Provide form_id or slug"}, None
    changes = _form_changes(args)
    if isinstance(changes, str):
        return {"ok": False, "error": changes}, None
    sets, params = changes
    if fid is not None:
        where = sql.SQL("id = %s")
        params.append(int(fid))
    else:
        where = sql.SQL("slug = %s")
        params.append(fslug)
    row = conn.execute(
        sql.SQL("UPDATE city_forms SET {} WHERE {} RETURNING id, slug, title").format(
            sql.SQL(", ").join(sets), where
        ),
        tuple(params),
    ).fetchone()
    if not row:
        return {"ok": False, "error": "Form not found"}, None
    audit.record_audit(username, "form.updated", "city_forms", row[0], f"Updated form '{row[2]}' via AI assistant", conn=conn)
    return (
        {"ok": True, "form_id": row[0], "slug": row[1], "title": row[2]},
        {"tool": name, "summary": f"Updated form '{row[2]}' (#{row[0]})", "route": "/app/forms-manage"},
    )


TOOLS: dict[str, ToolHandler] = {
    "list_notices": _list_notices,
    "list_blog_posts": _list_blog_posts,
    "update_urgent_alert": _update_urgent_alert,
    "search_portal_info": _search_portal_info,
    "create_directory_entry": _create_directory_entry,
    "create_faq": _create_faq,
    "create_page": _create_page,
    "list_pages": _list_pages,
    "update_page": _update_page,
    "search_directory": _search_directory,
    "list_forms": _list_forms,
    "update_directory_entry": _update_directory_entry,
    "list_faqs": _list_faqs,
    "update_faq": _update_faq,
    "list_form_submissions": _list_form_submissions,
    "update_form": _update_form,
}
