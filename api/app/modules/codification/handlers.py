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


"""What the assistant's tools for this module do. ``codification_tools.py`` says who may use each."""
from __future__ import annotations

from ...auth.roles import has_permission
from . import queries
from .models import ChapterIn, SectionIn, SectionPatch
from .services import add_chapter, add_section, edit_section
from ...db import pool
from ...db.rows import returned_row
from ...registry.tool_call import ToolCall, ToolResult
from ...registry.tool_helpers import (
    extract_search_terms,
    text_arg,
)
from ...text.untrusted_text import wrap_untrusted


def search_city_code_tool(call: ToolCall) -> ToolResult:
    conn, args, user = call.conn, call.args, call.user
    q = str(args.get("query") or "").strip()
    terms = extract_search_terms(q)
    drafts = has_permission(user, "codification.manage")
    if terms:
        rows = queries.best_matches(conn, terms, include_drafts=drafts, limit=12)
        index_rows = queries.matching_titles(conn, terms, include_drafts=drafts, limit=30)
    else:
        rows = index_rows = queries.first_sections(conn, include_drafts=drafts, limit=10)
    sections = []
    for r in rows:
        body_txt = (r["body"] or "").strip()
        parent_label = f"{r['parent_number']} {r['parent_title']}".strip() if (r["parent_number"] or r["parent_title"]) else ""
        sections.append({
            "section_number": r["section_number"],
            "title": r["title"],
            "chapter": r["chapter"] or "",
            "parent": parent_label,
            "body": wrap_untrusted(body_txt[:4500]),
            "truncated": len(body_txt) > 4500,
        })
    return (
        {
            "ok": True,
            "sections": sections,
            "matching_index": [
                {"section_number": ir["section_number"], "title": ir["title"], "chapter": ir["chapter"] or ""}
                for ir in index_rows
            ],
        },
        None,
    )


def get_city_code_section_tool(call: ToolCall) -> ToolResult:
    conn, args, user = call.conn, call.args, call.user
    sec = str(args.get("section_number") or "").strip()
    row = queries.section_by_number(conn, sec, include_drafts=has_permission(user, "codification.manage"))
    if not row:
        return ({"ok": False, "error": f"Code section '{sec}' not found"}, None)
    body_txt = (row["body"] or "").strip()
    parent_label = f"{row['parent_number']} {row['parent_title']}".strip() if (row["parent_number"] or row["parent_title"]) else ""
    return (
        {
            "ok": True,
            "section_number": row["section_number"],
            "title": row["title"],
            "chapter": row["chapter"] or "",
            "parent": parent_label,
            "body": wrap_untrusted(body_txt[:16000]),
            "truncated": len(body_txt) > 16000,
        },
        None,
    )


def update_code_section_tool(args: dict, user: dict) -> tuple[dict, dict | None]:
    section_id = args.get("section_id")
    number = str(args.get("section_number") or "").strip()
    if section_id is None and not number:
        return {"ok": False, "error": "Either section_id or section_number is required"}, None
    if section_id is None:
        with pool.connection() as conn:
            matches = conn.execute(
                "SELECT id FROM code_sections WHERE LOWER(section_number) = LOWER(%s) LIMIT 2", (number,)
            ).fetchall()
        if not matches:
            return {"ok": False, "error": "Code section not found"}, None
        if len(matches) > 1:
            return {"ok": False, "error": f"Multiple code sections match '{number}'; specify section_id"}, None
        section_id = matches[0]["id"]
    fields = {
        k: args[k] for k in ("title", "body", "summary", "ordinance_ref", "is_published") if args.get(k) is not None
    }
    if not fields:
        return {"ok": False, "error": "No fields provided to update"}, None
    changes_text = any(k in fields for k in ("title", "body", "ordinance_ref"))
    row = edit_section(
        int(section_id),
        SectionPatch(**fields, change_summary="Section updated via AI assistant" if changes_text else ""),
        user,
    )
    return (
        {"ok": True, "section_id": row["id"], "section_number": row["section_number"], "title": row["title"]},
        {"summary": f"Updated code section {row['section_number']}: {row['title']}", "route": "/app/codification-admin"},
    )


def create_code_chapter_tool(args: dict, user: dict) -> tuple[dict, dict | None]:
    with pool.connection() as conn:
        next_sort = returned_row(conn.execute("SELECT COALESCE(MAX(sort_order), 0) + 1 FROM code_chapters"))[0]
    row = add_chapter(
        ChapterIn(
            code_prefix=text_arg(args, "code_prefix"),
            title=text_arg(args, "title"),
            description=text_arg(args, "description"),
            sort_order=next_sort,
            is_published=bool(args.get("is_published")),
        ),
        user,
    )
    return (
        {"ok": True, "chapter_id": row["id"], "code_prefix": row["code_prefix"], "title": row["title"], "is_published": row["is_published"]},
        {"summary": f"Created code chapter {row['code_prefix']}: {row['title']}", "route": "/app/codification-admin"},
    )


def create_code_section_tool(args: dict, user: dict) -> tuple[dict, dict | None]:
    chapter_id = int(args["chapter_id"])
    with pool.connection() as conn:
        if not conn.execute("SELECT 1 FROM code_chapters WHERE id = %s", (chapter_id,)).fetchone():
            return {"ok": False, "error": f"Code chapter #{chapter_id} not found"}, None
        next_sort = returned_row(conn.execute(
            "SELECT COALESCE(MAX(sort_order), 0) + 1 FROM code_sections WHERE chapter_id = %s", (chapter_id,)
        ))[0]
    row = add_section(
        SectionIn(
            chapter_id=chapter_id,
            section_number=text_arg(args, "section_number"),
            title=text_arg(args, "title"),
            body=text_arg(args, "body"),
            summary=text_arg(args, "summary"),
            ordinance_ref=text_arg(args, "ordinance_ref"),
            sort_order=next_sort,
            is_published=bool(args.get("is_published")),
        ),
        user,
    )
    return (
        {"ok": True, "section_id": row["id"], "section_number": row["section_number"], "title": row["title"], "is_published": row["is_published"]},
        {"summary": f"Created code section {row['section_number']}: {row['title']}", "route": "/app/codification-admin"},
    )
