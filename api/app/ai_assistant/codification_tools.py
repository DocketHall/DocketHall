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

"""Assistant tools for the city code."""
from __future__ import annotations

from psycopg import sql

from ..auth.roles import has_permission
from .tool_helpers import (
    _extract_search_terms,
)
from ..tool_call import ToolCall, ToolHandler, ToolResult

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


def _search_city_code(call: ToolCall) -> ToolResult:
    conn, args, user = call.conn, call.args, call.user
    q = str(args.get("query") or "").strip()
    terms = _extract_search_terms(q)
    pub_code_clause = (
        None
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


def _get_city_code_section(call: ToolCall) -> ToolResult:
    conn, args, user = call.conn, call.args, call.user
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


TOOLS: dict[str, ToolHandler] = {
    "search_city_code": _search_city_code,
    "get_city_code_section": _get_city_code_section,
}
