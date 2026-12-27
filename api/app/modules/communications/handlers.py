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

import json
from typing import Literal

from psycopg import sql

from ... import audit
from .pages import queries as page_queries
from .forms import queries as form_queries
from .directory import queries as directory_queries
from ...auth import config as auth_config
from ...auth.roles import has_permission
from .blog import queries as blog_queries
from .blog.helpers import PostIn, PostPatch, first_category_id
from .blog.routes import add_post, edit_post
from ...email_addresses import validate_optional_email
from ...civic_time import city_today
from ...dates import parse_optional_date
from ...db import pool
from .directory import ContactIn, ContactPatch, FaqIn, FaqPatch
from ...email_addresses import normalize_forward_emails
from .forms import FormPatch, clean_fields
from ...module_parts import PublicSection
from .notices import NoticeIn, NoticePatch, add_notice, edit_notice
from .notices import queries as notice_queries
from .pages import PageIn, PagePatch
from ...registry import get_enabled_modules, is_feature_enabled, is_public_card_enabled
from ...site_settings.models import GeneralPreferencesIn
from ...site_settings.queries import save_preference_columns
from ...slugs import slugify
from ...tool_call import ToolCall, ToolResult
from ...tool_helpers import (
    extract_search_terms,
    find_cms_record,
    require_cms_record,
    require_new_title,
    require_screen_limits,
    require_text,
    section_is_open,
    text_arg,
)
from ...untrusted_text import wrap_untrusted

BLOG = PublicSection("blog", staff=("blog.manage",))
DIRECTORY = PublicSection("directory", staff=("directory.manage",))
FORMS = PublicSection("forms", staff=("forms.manage",))
NOTICES = PublicSection("notices", staff=("notices.manage",))
PAGES = PublicSection("pages", staff=("pages.manage",))


def format_blog_body(body_txt: str) -> str:
    txt = body_txt.strip()
    if not txt:
        return ""
    return txt if txt.lstrip().startswith("<") else f"<p>{txt}</p>"


def _published(status: str) -> bool | None:
    return {"draft": False, "published": True}.get(status)


def list_notices_tool(call: ToolCall) -> ToolResult:
    conn, args, user = call.conn, call.args, call.user
    lim = max(1, min(int(args.get("limit") or 10), 25))
    q = str(args.get("search") or "").strip()
    st = str(args.get("status") or "all").strip().lower()
    manages = has_permission(user, "notices.manage")
    rows = notice_queries.latest_notices(
        conn, public_only=not manages, published=_published(st) if manages else None, search=q, limit=lim
    )
    return (
        {
            "ok": True,
            "notices": [
                {
                    "id": r["id"],
                    "title": r["title"],
                    "category": r["category"],
                    "summary": r["summary"],
                    "is_published": r["is_published"],
                    "publish_at": r["publish_at"].isoformat() if r["publish_at"] else None,
                }
                for r in rows
            ],
        },
        None,
    )


def list_blog_posts_tool(call: ToolCall) -> ToolResult:
    conn, args, user = call.conn, call.args, call.user
    lim = max(1, min(int(args.get("limit") or 10), 25))
    q = str(args.get("search") or "").strip()
    st = str(args.get("status") or "all").strip().lower()
    manages = has_permission(user, "blog.manage")
    rows = blog_queries.latest_posts(
        conn, public_only=not manages, published=_published(st) if manages else None, search=q, limit=lim
    )
    return (
        {
            "ok": True,
            "posts": [
                {
                    "id": r["id"],
                    "slug": r["slug"],
                    "title": r["title"],
                    "summary": r["lead_in"],
                    "is_published": r["is_published"],
                    "publish_at": r["publish_at"].isoformat() if r["publish_at"] else None,
                }
                for r in rows
            ],
        },
        None,
    )


def update_urgent_alert_tool(call: ToolCall) -> ToolResult:
    conn, name, args = call.conn, call.name, call.args
    if auth_config.is_demo_mode():
        return {"ok": False, "error": "Updating urgent alerts is disabled in demo mode"}, None
    enabled = bool(args.get("enabled", False))
    msg = str(args.get("message") or "").strip()
    require_screen_limits(GeneralPreferencesIn, alert_enabled=enabled, alert_message=msg)
    if enabled and not msg:
        return {"ok": False, "error": "An urgent alert needs a message"}, None
    save_preference_columns(conn, {"alert_enabled": enabled, "alert_message": msg if enabled else ""})
    return (
        {"ok": True, "urgent_alert_enabled": enabled, "message": msg},
        {"tool": name, "summary": f"{'Enabled' if enabled else 'Cleared'} urgent alert banner", "route": "/app/preferences-general"},
    )


def search_portal_info_tool(call: ToolCall) -> ToolResult:
    conn, args, user = call.conn, call.args, call.user
    q = str(args.get("query") or "").strip()
    terms = extract_search_terms(q) or [q]
    pages = faqs = notices = posts = []
    if section_is_open(PAGES, user):
        pages = page_queries.pages_mentioning(conn, terms, public_only=not has_permission(user, "pages.manage"), limit=5)
    if section_is_open(DIRECTORY, user):
        faqs = directory_queries.faqs_mentioning(conn, terms, public_only=not has_permission(user, "directory.manage"), limit=5)
    if section_is_open(NOTICES, user):
        notices = notice_queries.notices_mentioning(conn, terms, public_only=not has_permission(user, "notices.manage"), limit=5)
    if is_feature_enabled("communications", "blog") and section_is_open(BLOG, user):
        posts = blog_queries.posts_mentioning(conn, terms, public_only=not has_permission(user, "blog.manage"), limit=5)
    return (
        {
            "ok": True,
            "portal_links": {
                card.id: card.path for m in get_enabled_modules() for card in m.public.cards
                if card.path and is_public_card_enabled(card.id)
            },
            "pages": [{"slug": r["slug"], "title": r["title"], "url": f"/pages/{r['slug']}", "summary": r["summary"], "body": (r["body"] or "")[:1500]} for r in pages],
            "faqs": [{"question": r["question"], "answer": (r["answer"] or "")[:1000], "url": "/directory"} for r in faqs],
            "notices": [{"id": r["id"], "title": r["title"], "url": f"/notices/{r['id']}", "summary": r["summary"], "body": (r["body"] or "")[:1000]} for r in notices],
            "blog_posts": [{"slug": r["slug"], "title": r["title"], "url": f"/blog/{r['slug']}", "lead_in": r["lead_in"], "body": (r["body"] or "")[:1000]} for r in posts],
        },
        None,
    )


def create_directory_entry_tool(call: ToolCall) -> ToolResult:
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
    values = {
        "name": entry_name,
        "title_role": role,
        "department": dept,
        "email": email,
        "phone": phone,
        "is_elected": elected,
        "is_public": bool(args.get("is_public")),
    }
    require_text(entry_name, "Name is required")
    require_screen_limits(ContactIn, **values)
    row = directory_queries.insert_contact(conn, values)
    return (
        {"ok": True, "entry_id": row["id"], "name": entry_name},
        {"tool": name, "summary": f"Added directory contact: {entry_name}", "route": "/app/directory-manage"},
    )


def create_faq_tool(call: ToolCall) -> ToolResult:
    conn, name, args = call.conn, call.name, call.args
    q = str(args.get("question") or "").strip()
    a = str(args.get("answer") or "").strip()
    cat = str(args.get("category") or "").strip() or "General"
    values = {"question": q, "answer": a, "category": cat, "is_public": bool(args.get("is_public"))}
    require_text(q, "Question is required")
    require_screen_limits(FaqIn, **values)
    row = directory_queries.insert_faq(conn, values)
    return (
        {"ok": True, "faq_id": row["id"], "question": q},
        {"tool": name, "summary": f"Added FAQ: {q[:60]}", "route": "/app/directory-manage"},
    )


def create_page_tool(call: ToolCall) -> ToolResult:
    conn, name, args, username = call.conn, call.name, call.args, call.username
    title = str(args.get("title") or "").strip()
    summary = str(args.get("summary") or "").strip()
    body_txt = str(args.get("body") or "").strip()
    is_pub = bool(args.get("is_public"))
    require_text(title, "Page title is required")
    slug = slugify(title, "page", 80)
    existing = conn.execute(
        "SELECT id, is_public, slug FROM city_pages WHERE slug = %s OR LOWER(trim(title)) = LOWER(%s) ORDER BY id DESC LIMIT 1",
        (slug, title),
    ).fetchone()
    if existing:
        return (
            {"ok": False, "error": f"A page titled '{title}' already exists (page_id={existing['id']}, slug={existing['slug']}). Use update_page to modify or publish/unpublish it."},
            None,
        )
    values = {"title": title, "summary": summary, "body": body_txt, "is_public": is_pub}
    require_screen_limits(PageIn, **values)
    row = page_queries.insert_page(conn, {"slug": slug, **values, "updated_by": username})
    return (
        {"ok": True, "page_id": row["id"], "slug": row["slug"], "title": title, "is_public": is_pub},
        {"tool": name, "summary": f"Created page: {title}", "route": "/app/pages-manage"},
    )


def list_pages_tool(call: ToolCall) -> ToolResult:
    conn, args, user = call.conn, call.args, call.user
    lim = max(1, min(int(args.get("limit") or 10), 25))
    q = str(args.get("search") or "").strip()
    rows = page_queries.latest_pages(conn, public_only=not has_permission(user, "pages.manage"), search=q, limit=lim)
    return (
        {
            "ok": True,
            "pages": [
                {
                    "id": r["id"],
                    "slug": r["slug"],
                    "title": r["title"],
                    "summary": r["summary"],
                    "is_public": r["is_public"],
                    "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
                }
                for r in rows
            ],
        },
        None,
    )


def update_page_tool(call: ToolCall) -> ToolResult:
    conn, name, args, username = call.conn, call.name, call.args, call.username
    target = find_cms_record(conn, "city_pages", args.get("page_id"), str(args.get("title_match") or args.get("title") or ""), has_slug=True)
    if not target:
        return ({"ok": False, "error": "Page not found. Use list_pages to find the page ID or exact title."}, None)
    pg_id = target["id"]
    changes: dict = {}
    if args.get("title"):
        changes["title"] = str(args["title"]).strip()
        require_text(changes["title"], "Page title cannot be empty")
    if args.get("summary") is not None:
        changes["summary"] = str(args["summary"]).strip()
    if args.get("body"):
        changes["body"] = str(args["body"]).strip()
    if args.get("is_public") is not None:
        changes["is_public"] = bool(args["is_public"])
    require_screen_limits(PagePatch, **changes)
    row = page_queries.update_page(conn, pg_id, changes, username, "id, slug, title, is_public")
    if not row:
        return {"ok": False, "error": "Page not found. Use list_pages to find the page ID or exact title."}, None
    return (
        {"ok": True, "page_id": row["id"], "slug": row["slug"], "title": row["title"], "is_public": row["is_public"]},
        {"tool": name, "summary": f"Updated page '{row['title']}' ({'published' if row['is_public'] else 'draft'})", "route": "/app/pages-manage"},
    )


def search_directory_tool(call: ToolCall) -> ToolResult:
    conn, args, user = call.conn, call.args, call.user
    q = str(args.get("query") or "").strip()
    rows = directory_queries.find_contacts(conn, q, public_only=not has_permission(user, "directory.manage"), limit=20)
    return (
        {
            "ok": True,
            "contacts": [
                {"id": r["id"], "name": r["name"], "title_role": r["title_role"], "department": r["department"], "email": r["email"], "phone": r["phone"], "office_hours": r["office_hours"], "is_elected": r["is_elected"]}
                for r in rows
            ],
        },
        None,
    )


def list_forms_tool(call: ToolCall) -> ToolResult:
    conn, args, user = call.conn, call.args, call.user
    q = str(args.get("query") or "").strip()
    is_mgr = has_permission(user, "forms.manage")
    rows = form_queries.find_forms(conn, q, open_on=None if is_mgr else city_today(conn), limit=20)
    forms_out = []
    for r in rows:
        item = {
            "id": r["id"],
            "slug": r["slug"],
            "title": r["title"],
            "kind": r["form_kind"],
            "description": (r["description"] or "")[:500],
            "fields": list(r["fields"]) if isinstance(r["fields"], list) else [],
            "allow_anonymous": bool(r["allow_anonymous"]),
            "closes_at": r["closes_at"].isoformat() if r["closes_at"] else None,
            "is_public": bool(r["is_public"]),
        }
        if is_mgr:
            item["forward_emails"] = r["forward_emails"] or ""
        forms_out.append(item)
    return (
        {"ok": True, "forms": forms_out},
        None,
    )


def update_directory_entry_tool(call: ToolCall) -> ToolResult:
    conn, name, args, username = call.conn, call.name, call.args, call.username
    eid = args.get("entry_id")
    nmatch = str(args.get("name_match") or "").strip()
    where = sql.SQL("id = %s") if eid is not None else sql.SQL("LOWER(trim(name)) = LOWER(%s)")
    key_val = int(eid) if eid is not None else nmatch
    changes: dict = {}
    if args.get("email") is not None:
        try:
            changes["email"] = validate_optional_email(str(args["email"]))
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}, None
    for k in ("title_role", "department", "phone", "office_hours"):
        if args.get(k) is not None:
            changes[k] = str(args[k]).strip()
    if args.get("is_public") is not None:
        changes["is_public"] = bool(args["is_public"])
    if not changes:
        return {"ok": False, "error": "No fields provided"}, None
    require_screen_limits(ContactPatch, **changes)
    matches = conn.execute(
        sql.SQL("SELECT id FROM city_directory_entries WHERE {} LIMIT 2").format(where), (key_val,)
    ).fetchall()
    if len(matches) > 1:
        return {"ok": False, "error": f"Several directory contacts are named '{nmatch}'; specify entry_id"}, None
    row = directory_queries.update_contact(conn, matches[0]["id"], changes, "id, name") if matches else None
    if not row:
        return {"ok": False, "error": "Directory contact not found"}, None
    audit.record_audit(username, "directory.contact_update", "city_directory_entries", row["id"], f"Updated directory contact '{row['name']}' via AI assistant", conn=conn)
    return (
        {"ok": True, "entry_id": row["id"], "name": row["name"]},
        {"tool": name, "summary": f"Updated directory contact '{row['name']}'", "route": "/app/directory-manage"},
    )


def list_faqs_tool(call: ToolCall) -> ToolResult:
    conn, args, user = call.conn, call.args, call.user
    lim = max(1, min(int(args.get("limit") or 15), 30))
    q = str(args.get("search") or "").strip()
    rows = directory_queries.faqs_mentioning(conn, [q], public_only=not has_permission(user, "directory.manage"), limit=lim)
    return (
        {"ok": True, "faqs": [{"id": r["id"], "question": r["question"], "answer": r["answer"], "category": r["category"], "is_public": r["is_public"]} for r in rows]},
        None,
    )


def update_faq_tool(call: ToolCall) -> ToolResult:
    conn, name, args, username = call.conn, call.name, call.args, call.username
    fid = int(args["faq_id"])
    changes: dict = {k: str(args[k]).strip() for k in ("question", "answer", "category") if args.get(k) is not None}
    if args.get("is_public") is not None:
        changes["is_public"] = bool(args["is_public"])
    if "question" in changes:
        require_text(changes["question"], "Question is required")
    require_screen_limits(FaqPatch, **changes)
    row = directory_queries.update_faq(conn, fid, changes, "id, question")
    if not row:
        return {"ok": False, "error": f"FAQ #{fid} not found"}, None
    audit.record_audit(username, "directory.faq_update", "city_faqs", row["id"], f"Updated FAQ #{row['id']} via AI assistant", conn=conn)
    return (
        {"ok": True, "faq_id": row["id"], "question": row["question"]},
        {"tool": name, "summary": f"Updated FAQ #{row['id']}", "route": "/app/directory-manage"},
    )


def list_form_submissions_tool(call: ToolCall) -> ToolResult:
    conn, args = call.conn, call.args
    fid = int(args["form_id"])
    lim = max(1, min(int(args.get("limit") or 15), 30))
    rows = form_queries.submissions_page(conn, fid, lim, 0)
    return (
        {"ok": True, "submissions": [{"id": r["id"], "submitter_name": wrap_untrusted(r["submitter_name"]), "submitter_email": wrap_untrusted(r["submitter_email"]), "submitter_phone": wrap_untrusted(r["submitter_phone"]), "responses": wrap_untrusted(json.dumps(r["responses"])) if r["responses"] is not None else "", "status": r["status"], "created_at": r["created_at"].isoformat() if r["created_at"] else None} for r in rows]},
        None,
    )


def _form_changes(args: dict) -> dict | str:
    """The columns ``update_form`` writes, or why they were refused."""
    changes: dict = {k: str(args[k]).strip() for k in ("title", "description") if args.get(k) is not None}
    if "title" in changes:
        require_text(changes["title"], "Form title cannot be empty")
    if args.get("forward_emails") is not None:
        try:
            changes["forward_emails"] = normalize_forward_emails(str(args["forward_emails"]))
        except ValueError as exc:
            return str(exc)
    if args.get("fields") is not None:
        changes["fields"] = clean_fields(list(args["fields"]))
    for k in ("allow_anonymous", "is_public"):
        if args.get(k) is not None:
            changes[k] = bool(args[k])
    require_screen_limits(FormPatch, **changes)
    if "fields" in changes:
        changes["fields"] = json.dumps(changes["fields"])
    if args.get("closes_at") is not None:
        raw_c = str(args["closes_at"]).strip()
        changes["closes_at"] = parse_optional_date(raw_c) if raw_c else None
    return changes


def update_form_tool(call: ToolCall) -> ToolResult:
    conn, name, args, username = call.conn, call.name, call.args, call.username
    fid = args.get("form_id")
    fslug = str(args.get("slug") or "").strip()
    if fid is None and not fslug:
        return {"ok": False, "error": "Provide form_id or slug"}, None
    changes = _form_changes(args)
    if isinstance(changes, str):
        return {"ok": False, "error": changes}, None
    where = {"id": int(fid)} if fid is not None else {"slug": fslug}
    row = form_queries.update_form(conn, where, changes, "id, slug, title")
    if not row:
        return {"ok": False, "error": "Form not found"}, None
    audit.record_audit(username, "form.update", "city_forms", row["id"], f"Updated form '{row['title']}' via AI assistant", conn=conn)
    return (
        {"ok": True, "form_id": row["id"], "slug": row["slug"], "title": row["title"]},
        {"tool": name, "summary": f"Updated form '{row['title']}' (#{row['id']})", "route": "/app/forms-manage"},
    )


def _notice_category(args: dict) -> Literal["news", "public_notice", "bid", "job"]:
    raw = text_arg(args, "category").lower()
    categories: dict[str, Literal["news", "bid", "job"]] = {"news": "news", "bid": "bid", "bid / rfp": "bid", "rfp": "bid", "job": "job", "job posting": "job"}
    return categories.get(raw, "public_notice")


# The names the Notices screen uses for each category.
_NOTICE_NAMES = {"news": "news post", "public_notice": "public notice", "bid": "bid / RFP", "job": "job posting"}


def create_notice_tool(args: dict, user: dict) -> tuple[dict, dict | None]:
    title, summary = text_arg(args, "title"), text_arg(args, "summary")
    require_new_title("city_notices", title, "notice", "update_notice", has_slug=False)
    row = add_notice(
        NoticeIn(
            title=title,
            category=_notice_category(args),
            summary=summary,
            body=text_arg(args, "body", summary or title),
            is_published=bool(args.get("is_public")),
        ),
        user,
    )
    return (
        {"ok": True, "notice_id": row["id"], "title": row["title"], "category": row["category"], "is_published": row["is_published"]},
        {"summary": f"Created {_NOTICE_NAMES[row['category']]} ({_state(row['is_published'])}): {row['title']}", "route": "/app/notices-manage"},
    )


def update_notice_tool(args: dict, user: dict) -> tuple[dict, dict | None]:
    notice_id = require_cms_record(
        "city_notices", args.get("notice_id"), text_arg(args, "title_match") or text_arg(args, "title"),
        "Notice", "list_notices", has_slug=False,
    )
    fields = _content_fields(args, summary_field="summary", flag="is_public")
    if text_arg(args, "category"):
        fields["category"] = _notice_category(args)
    row = edit_notice(notice_id, NoticePatch(**fields), user)
    return (
        {"ok": True, "notice_id": row["id"], "title": row["title"], "is_published": row["is_published"]},
        {"summary": f"Updated notice '{row['title']}' ({_state(row['is_published'])})", "route": "/app/notices-manage"},
    )


def _content_fields(args: dict, *, summary_field: str, flag: str) -> dict:
    """Changed fields of a notice or blog post. An empty title or body leaves the saved one alone."""
    fields: dict = {k: text_arg(args, k) for k in ("title", "body") if text_arg(args, k)}
    if args.get("summary") is not None:
        fields[summary_field] = text_arg(args, "summary")
    if args.get(flag) is not None:
        fields["is_published"] = bool(args[flag])
    return fields


def _state(published: bool) -> str:
    return "published" if published else "draft"


def create_blog_post_tool(args: dict, user: dict) -> tuple[dict, dict | None]:
    title = text_arg(args, "title")
    require_new_title("blog_posts", title, "blog post", "update_blog_post", has_slug=True)
    with pool.connection() as conn:
        category_id = first_category_id(conn)
    row = add_post(
        PostIn(
            category_id=category_id,
            title=title,
            lead_in=text_arg(args, "summary"),
            body=format_blog_body(text_arg(args, "body")),
            is_published=bool(args.get("is_published")),
        ),
        user,
    )
    return (
        {"ok": True, "post_id": row["id"], "slug": row["slug"], "title": row["title"], "is_published": row["is_published"]},
        {"summary": f"Created blog post ({_state(row['is_published'])}): {row['title']}", "route": "/app/blog-manage"},
    )


def update_blog_post_tool(args: dict, user: dict) -> tuple[dict, dict | None]:
    post_id = require_cms_record(
        "blog_posts", args.get("post_id"), text_arg(args, "title_match") or text_arg(args, "title"),
        "Blog post", "list_blog_posts", has_slug=True,
    )
    fields = _content_fields(args, summary_field="lead_in", flag="is_published")
    if "body" in fields:
        fields["body"] = format_blog_body(fields["body"])
    row = edit_post(post_id, PostPatch(**fields), user)
    return (
        {"ok": True, "post_id": row["id"], "slug": row["slug"], "title": row["title"], "is_published": row["is_published"]},
        {"summary": f"Updated blog post '{row['title']}' ({_state(row['is_published'])})", "route": "/app/blog-manage"},
    )
