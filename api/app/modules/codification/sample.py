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


"""An example for a city that has nothing yet."""

from ...db.rows import Conn, returned_row


def add_sample(conn: Conn, _username: str) -> dict[str, int]:
    """A published chapter with one section."""
    if returned_row(conn.execute("SELECT COUNT(*) FROM code_chapters"))[0]:
        return {"code_chapters": 0}
    ch = returned_row(conn.execute(
        "INSERT INTO code_chapters (code_prefix, title, description, sort_order, is_published) "
        "VALUES ('100', 'General Provisions', 'Definitions, rules of construction, and general penalties.', 1, TRUE) RETURNING id"
    ))
    conn.execute(
        "INSERT INTO code_sections (chapter_id, section_number, title, body, sort_order, is_published) "
        "VALUES (%s, '100.010', 'Definitions and Rules of Construction', %s, 1, TRUE)",
        (ch[0], "Unless the context otherwise requires, 'City' means the Municipality and 'Code' means this Municipal Code of Ordinances."),
    )
    return {"code_chapters": 1}
