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


"""Which code sections the public may see."""
from __future__ import annotations

from ...subscriptions.announcements import note_public
from ...db.rows import Conn

TOPIC = "codification"

# City Code sections the public may see: published, in a published chapter, with every parent published.
VISIBLE_SECTIONS_CTE = (
    "WITH RECURSIVE vis AS ("
    "  SELECT s.id, s.section_number, s.title, s.body, s.sort_order, ARRAY[s.id] AS path "
    "  FROM code_sections s "
    "  JOIN code_chapters c ON c.id = s.chapter_id "
    "  WHERE s.is_published = TRUE AND c.is_published = TRUE AND s.parent_id IS NULL "
    "  UNION ALL "
    "  SELECT cs.id, cs.section_number, cs.title, cs.body, cs.sort_order, vis.path || cs.id "
    "  FROM code_sections cs "
    "  JOIN vis ON cs.parent_id = vis.id "
    "  WHERE cs.is_published = TRUE AND NOT (cs.id = ANY(vis.path))"
    ") "
)


def with_all_below(conn: Conn, section_ids: list[int]) -> list[int]:
    """These sections and every section under them."""
    rows = conn.execute(
        "WITH RECURSIVE sub AS ("
        "  SELECT id FROM code_sections WHERE id = ANY(%s) "
        "  UNION "
        "  SELECT cs.id FROM code_sections cs JOIN sub ON cs.parent_id = sub.id"
        ") SELECT id FROM sub",
        (section_ids,),
    ).fetchall()
    return [r["id"] for r in rows]


def ancestors_published(conn: Conn, section_id: int) -> bool:
    """True when the section and every section above it are published."""
    row = conn.execute(
        "WITH RECURSIVE anc AS ("
        "  SELECT id, parent_id, is_published FROM code_sections WHERE id = %s "
        "  UNION ALL "
        "  SELECT cs.id, cs.parent_id, cs.is_published FROM code_sections cs JOIN anc ON cs.id = anc.parent_id"
        ") SELECT bool_and(is_published) FROM anc",
        (section_id,),
    ).fetchone()
    return bool(row and row[0])


def publicly_visible_ids(conn: Conn, section_ids: list[int]) -> set[int]:
    """Which of these sections residents can see: published, with everything above them."""
    rows = conn.execute(
        "WITH RECURSIVE anc AS ("
        "  SELECT id AS section_id, parent_id, is_published, chapter_id FROM code_sections WHERE id = ANY(%s) "
        "  UNION ALL "
        "  SELECT anc.section_id, cs.parent_id, cs.is_published, anc.chapter_id FROM code_sections cs JOIN anc ON cs.id = anc.parent_id"
        ") SELECT anc.section_id FROM anc JOIN code_chapters c ON c.id = anc.chapter_id "
        "GROUP BY anc.section_id HAVING bool_and(anc.is_published AND c.is_published)",
        (section_ids,),
    ).fetchall()
    return {r["section_id"] for r in rows}


def section_publicly_visible(conn: Conn, section_id: int) -> bool:
    """True when the section, every section above it, and its chapter are all published."""
    row = conn.execute(
        "SELECT c.is_published FROM code_sections s JOIN code_chapters c ON c.id = s.chapter_id WHERE s.id = %s",
        (section_id,),
    ).fetchone()
    return bool(row and row[0]) and ancestors_published(conn, section_id)


def note_visible(conn: Conn, section_ids: list[int]) -> None:
    """Note which of these residents can read. Call it before a change that may hide them: showing one again emails nobody."""
    note_public(conn, TOPIC, publicly_visible_ids(conn, section_ids))
