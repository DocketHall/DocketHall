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

from fastapi import HTTPException

from .pages import queries as page_queries
from .forms import queries as form_queries
from .directory import queries as directory_queries
from ...auth.roles import has_permission
from .blog import queries as blog_queries
from .blog.helpers import PostIn, PostPatch
from .blog.posts import add_post, edit_post
from ...values.civic_time import city_today
from ...db import pool
from .directory import ContactIn, ContactPatch, FaqIn, FaqPatch
from .directory.entries import add_contact, add_faq, change_contact, change_faq
from .forms import FormPatch
from .forms import definitions as form_definitions
from ...registry.module_parts import PublicSection
from .notices import NoticeIn, NoticePatch, add_notice, edit_notice
from .notices import queries as notice_queries
from .pages import PageIn, PagePatch
from .pages.content import add_page, change_page
from ...registry import get_enabled_modules, is_feature_enabled, is_public_card_enabled
from ...site_settings.general import update_general_preferences
from ...site_settings.models import GeneralPreferencesIn
from ...registry.tool_call import ToolCall, ToolResult
from ...registry.tool_helpers import (
    extract_search_terms,
    id_by_number,
    require_cms_record,
    require_new_title,
    section_is_open,
    sent_args,
    sent_flags,
    text_arg,
)
from ...text.untrusted_text import wrap_untrusted
from ...text.words import in_sentence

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


def update_urgent_alert_tool(args: dict, user: dict) -> ToolResult:
    enabled, message = bool(args.get("enabled")), text_arg(args, "message")
    # Both are sent, so that an old message never comes back with a new alert.
    update_general_preferences(GeneralPreferencesIn(alert_enabled=enabled, alert_message=message if enabled else ""), user)
    return (
        {"ok": True, "urgent_alert_enabled": enabled, "message": message},
        {"summary": f"{'Enabled' if enabled else 'Cleared'} urgent alert banner", "route": "/app/preferences-general"},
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


def create_directory_entry_tool(args: dict, user: dict) -> ToolResult:
    texts = {k: text_arg(args, k) for k in ("name", "title_role", "department", "email", "phone")}
    contact = add_contact(
        ContactIn.model_validate({**texts, "is_elected": bool(args.get("is_elected")), "is_public": bool(args.get("is_public"))}), user
    )
    return (
        {"ok": True, "entry_id": contact["id"], "name": contact["name"]},
        {"summary": f"Added directory contact: {contact['name']}", "route": "/app/directory-manage"},
    )


def create_faq_tool(args: dict, user: dict) -> ToolResult:
    texts = {k: text_arg(args, k) for k in ("question", "answer", "category")}
    faq = add_faq(FaqIn.model_validate({**texts, "is_public": bool(args.get("is_public"))}), user)
    return (
        {"ok": True, "faq_id": faq["id"], "question": faq["question"]},
        {"summary": f"Added FAQ: {faq['question'][:60]}", "route": "/app/directory-manage"},
    )


def create_page_tool(args: dict, user: dict) -> ToolResult:
    title = text_arg(args, "title")
    require_new_title("city_pages", title, "page", "update_page", has_slug=True)
    page = add_page(
        PageIn.model_validate({
            "title": title, "summary": text_arg(args, "summary"), "body": text_arg(args, "body"),
            "is_public": bool(args.get("is_public")),
        }),
        user,
    )
    return (
        {"ok": True, "page_id": page["id"], "slug": page["slug"], "title": page["title"], "is_public": page["is_public"]},
        {"summary": f"Created page: {page['title']}", "route": "/app/pages-manage"},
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


def update_page_tool(args: dict, user: dict) -> ToolResult:
    page_id = require_cms_record(
        "city_pages", args.get("page_id"), text_arg(args, "title_match") or text_arg(args, "title"),
        "Page", "list_pages", has_slug=True,
    )
    fields = {**_content_texts(args, summary_field="summary"), **sent_flags(args, "is_public")}
    page = change_page(page_id, PagePatch(**fields), user)
    return (
        {"ok": True, "page_id": page["id"], "slug": page["slug"], "title": page["title"], "is_public": page["is_public"]},
        {"summary": f"Updated page '{page['title']}' ({_state(page['is_public'])})", "route": "/app/pages-manage"},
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


def _contact_named(name: str) -> int:
    with pool.connection() as conn:
        found = directory_queries.contacts_named(conn, name)
    if len(found) > 1:
        raise HTTPException(status_code=409, detail=f"Several directory contacts are named '{name}'; specify entry_id")
    if not found:
        raise HTTPException(status_code=404, detail="Directory contact not found")
    return found[0]["id"]


def update_directory_entry_tool(args: dict, user: dict) -> ToolResult:
    changes = {**sent_args(args, "email", "title_role", "department", "phone", "office_hours"), **sent_flags(args, "is_public")}
    if not changes:
        return {"ok": False, "error": "No fields provided"}, None
    contact_id = int(args["entry_id"]) if args.get("entry_id") is not None else _contact_named(text_arg(args, "name_match"))
    contact = change_contact(contact_id, ContactPatch.model_validate(changes), user)
    return (
        {"ok": True, "entry_id": contact["id"], "name": contact["name"]},
        {"summary": f"Updated directory contact '{contact['name']}'", "route": "/app/directory-manage"},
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


def update_faq_tool(args: dict, user: dict) -> ToolResult:
    changes = {**sent_args(args, "question", "answer", "category"), **sent_flags(args, "is_public")}
    faq = change_faq(int(args["faq_id"]), FaqPatch.model_validate(changes), user)
    return (
        {"ok": True, "faq_id": faq["id"], "question": faq["question"]},
        {"summary": f"Updated FAQ #{faq['id']}", "route": "/app/directory-manage"},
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


def update_form_tool(args: dict, user: dict) -> ToolResult:
    slug = text_arg(args, "slug")
    if args.get("form_id") is None and not slug:
        return {"ok": False, "error": "Provide form_id or slug"}, None
    form_id = int(args["form_id"]) if args.get("form_id") is not None else id_by_number("city_forms", "slug", slug, "Form")
    changes = {
        **sent_args(args, "title", "description", "forward_emails", "closes_at"),
        **sent_flags(args, "allow_anonymous", "is_public"),
        **({"fields": args["fields"]} if args.get("fields") is not None else {}),
    }
    form = form_definitions.update(form_id, FormPatch.model_validate(changes), user)
    return (
        {"ok": True, "form_id": form["id"], "slug": form["slug"], "title": form["title"]},
        {"summary": f"Updated form '{form['title']}' (#{form['id']})", "route": "/app/forms-manage"},
    )


def _notice_category(args: dict) -> Literal["news", "public_notice", "bid", "job"]:
    raw = text_arg(args, "category").lower()
    categories: dict[str, Literal["news", "bid", "job"]] = {"news": "news", "bid": "bid", "bid / rfp": "bid", "rfp": "bid", "job": "job", "job posting": "job"}
    return categories.get(raw, "public_notice")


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
        {"summary": f"Created {in_sentence('notice_category', row['category'])} ({_state(row['is_published'])}): {row['title']}", "route": "/app/notices-manage"},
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


def _content_texts(args: dict, *, summary_field: str) -> dict:
    """The changed texts of a page, notice or blog post. An empty title or body leaves the saved one alone."""
    texts = {k: text_arg(args, k) for k in ("title", "body") if text_arg(args, k)}
    if args.get("summary") is not None:
        texts[summary_field] = text_arg(args, "summary")
    return texts


def _content_fields(args: dict, *, summary_field: str, flag: str) -> dict:
    """The same with what makes a notice or blog post public."""
    fields: dict = _content_texts(args, summary_field=summary_field)
    if args.get(flag) is not None:
        fields["is_published"] = bool(args[flag])
    return fields


def _state(published: bool) -> str:
    return "published" if published else "draft"


def create_blog_post_tool(args: dict, user: dict) -> tuple[dict, dict | None]:
    title = text_arg(args, "title")
    require_new_title("blog_posts", title, "blog post", "update_blog_post", has_slug=True)
    with pool.connection() as conn:
        category_id = blog_queries.first_category_id(conn)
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
