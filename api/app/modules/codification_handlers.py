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

from psycopg import sql

from ..auth.roles import has_permission
from ..codification.routes import ChapterIn, SectionIn, SectionPatch, add_chapter, add_section, edit_section
from ..db import pool
from ..rows import returned_row
from ..tool_call import ToolCall, ToolResult
from ..tool_helpers import (
    extract_search_terms,
    text_arg,
)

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


def search_city_code_tool(call: ToolCall) -> ToolResult:
    conn, args, user = call.conn, call.args, call.user
    q = str(args.get("query") or "").strip()
    terms = extract_search_terms(q)
    pub_code_clause = (
        None
        if has_permission(user, "codification.manage")
        else sql.SQL(f"s.is_published = TRUE AND COALESCE(c.is_published, TRUE) = TRUE AND {_PUBLISHED_ANCESTORS_SQL}")
    )
    if not terms:
        where_sql = (sql.SQL("WHERE ") + pub_code_clause + sql.SQL(" ")) if pub_code_clause else sql.SQL("")
        rows = conn.execute(
            sql.SQL(
                "SELECT s.section_number, s.title, s.body, c.title AS chapter, "
                "p.section_number AS parent_number, p.title AS parent_title "
                "FROM code_sections s "
                "LEFT JOIN code_chapters c ON c.id = s.chapter_id "
                "LEFT JOIN code_sections p ON p.id = s.parent_id "
                "{}ORDER BY s.sort_order ASC, s.id ASC LIMIT 10"
            ).format(where_sql)
        ).fetchall()
        index_rows = rows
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
                "SELECT s.section_number, s.title, s.body, c.title AS chapter, "
                "p.section_number AS parent_number, p.title AS parent_title, ({}) AS score "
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
                "SELECT s.section_number, s.title, c.title AS chapter "
                "FROM code_sections s "
                "LEFT JOIN code_chapters c ON c.id = s.chapter_id "
                "WHERE {} "
                "ORDER BY s.sort_order ASC, s.id ASC LIMIT 30"
            ).format(full_where),
            tuple(where_params),
        ).fetchall()
    sections = []
    for r in rows:
        body_txt = (r["body"] or "").strip()
        parent_label = f"{r['parent_number']} {r['parent_title']}".strip() if (r["parent_number"] or r["parent_title"]) else ""
        sections.append({
            "section_number": r["section_number"],
            "title": r["title"],
            "chapter": r["chapter"] or "",
            "parent": parent_label,
            "body": body_txt[:4500],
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
    pub_code_and = (
        ""
        if has_permission(user, "codification.manage")
        else f" AND s.is_published = TRUE AND COALESCE(c.is_published, TRUE) = TRUE AND {_PUBLISHED_ANCESTORS_SQL}"
    )
    row = conn.execute(
        "SELECT s.section_number, s.title, s.body, c.title AS chapter, "
        "p.section_number AS parent_number, p.title AS parent_title "
        "FROM code_sections s "
        "LEFT JOIN code_chapters c ON c.id = s.chapter_id "
        "LEFT JOIN code_sections p ON p.id = s.parent_id "
        f"WHERE s.section_number = %s{pub_code_and}",
        (sec,),
    ).fetchone()
    if not row:
        row = conn.execute(
            "SELECT s.section_number, s.title, s.body, c.title AS chapter, "
            "p.section_number AS parent_number, p.title AS parent_title "
            "FROM code_sections s "
            "LEFT JOIN code_chapters c ON c.id = s.chapter_id "
            "LEFT JOIN code_sections p ON p.id = s.parent_id "
            f"WHERE s.section_number ILIKE %s{pub_code_and} ORDER BY s.id ASC LIMIT 1",
            (f"%{sec}%",),
        ).fetchone()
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
            "body": body_txt[:16000],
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
