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

"""The sections of the City Code that cases point to. Everything complaints read of the code is read here."""
from __future__ import annotations

import logging
from collections.abc import Iterable

from ..rows import Conn

logger = logging.getLogger(__name__)


def section_exists(conn: Conn, section_id: int) -> bool:
    return conn.execute("SELECT 1 FROM code_sections WHERE id = %s", (section_id,)).fetchone() is not None


def linked_sections(conn: Conn, section_ids: Iterable[int | None]) -> dict[int, dict]:
    """What a case shows of each section, by ID. A case can be read without them, so a failure leaves them out."""
    wanted = sorted({number for number in section_ids if number})
    if not wanted:
        return {}
    try:
        with conn.transaction():
            rows = conn.execute(
                "SELECT s.id, s.section_number, s.title, s.summary, c.code_prefix, c.title AS chapter_title "
                "FROM code_sections s LEFT JOIN code_chapters c ON c.id = s.chapter_id "
                "WHERE s.id = ANY(%s)",
                (wanted,),
            ).fetchall()
    except Exception:
        logger.warning("Could not load code sections", exc_info=True)
        return {}
    return {
        r["id"]: {
            "id": r["id"],
            "section_number": r["section_number"] or "",
            "title": r["title"] or "",
            "summary": r["summary"] or "",
            "chapter_number": r["code_prefix"] or "",
            "chapter_title": r["chapter_title"] or "",
        }
        for r in rows
    }


def linked_section(conn: Conn, section_id: int | None) -> dict | None:
    return linked_sections(conn, [section_id]).get(section_id or 0)
