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

"""The SQL that reads and replaces the text of a City Code section. The rules are in section_text and bulk_workers."""
from __future__ import annotations

from datetime import date, datetime

from ...db.rows import Conn, Row, returned_row

# ------------------------------------------------------------------ reading


def section_body(conn: Conn, section_id: int) -> Row | None:
    return conn.execute("SELECT body FROM code_sections WHERE id = %s", (section_id,)).fetchone()


def section_updated_at(conn: Conn, section_id: int) -> datetime:
    return returned_row(conn.execute("SELECT updated_at FROM code_sections WHERE id = %s", (section_id,)))[0]


def pdf_of_section(conn: Conn, section_id: int) -> Row | None:
    return conn.execute("SELECT object_key, source_pdf_url FROM code_sections WHERE id = %s", (section_id,)).fetchone()


def revisions(conn: Conn, section_id: int) -> list[Row]:
    return conn.execute(
        "SELECT id, ordinance_number, effective_date, change_summary, previous_body, new_body, edited_by, created_at "
        "FROM code_revisions WHERE section_id = %s ORDER BY id DESC",
        (section_id,),
    ).fetchall()


def lock_section_for_pdf(conn: Conn, section_id: int) -> Row | None:
    return conn.execute(
        "SELECT chapter_id, object_key, body, ordinance_ref, effective_date, article, node_type "
        "FROM code_sections WHERE id = %s FOR UPDATE",
        (section_id,),
    ).fetchone()


_TO_REFORMAT = "SELECT body, ordinance_ref, effective_date, updated_at FROM code_sections WHERE id = %s"
_TO_SPLIT = "SELECT chapter_id, section_number, body, ordinance_ref, effective_date, updated_at FROM code_sections WHERE id = %s"


def section_to_reformat(conn: Conn, section_id: int) -> Row | None:
    return conn.execute(_TO_REFORMAT, (section_id,)).fetchone()


def lock_section_to_reformat(conn: Conn, section_id: int) -> Row | None:
    return conn.execute(_TO_REFORMAT + " FOR UPDATE", (section_id,)).fetchone()


def section_to_split(conn: Conn, section_id: int) -> Row | None:
    return conn.execute(_TO_SPLIT, (section_id,)).fetchone()


def lock_section_to_split(conn: Conn, section_id: int) -> Row | None:
    return conn.execute(_TO_SPLIT + " FOR UPDATE", (section_id,)).fetchone()


# ------------------------------------------------------------------ replacing
# These ask nobody whether to replace what somebody else wrote. The caller does that first where a person has a form open.


def attach_pdf(conn: Conn, section_id: int, object_key: str) -> None:
    conn.execute("UPDATE code_sections SET object_key = %s, updated_at = now() WHERE id = %s", (object_key, section_id))


def save_pdf_with_text(
    conn: Conn, section_id: int, *, object_key: str, node_type: str, body: str, ordinance_ref: str,
    effective_date: date | None, article: str,
) -> None:
    conn.execute(
        "UPDATE code_sections SET object_key = %s, node_type = %s, body = %s, ordinance_ref = %s, effective_date = %s, article = %s, updated_at = now() WHERE id = %s",
        (object_key, node_type, body, ordinance_ref, effective_date, article, section_id),
    )


def save_text_from_pdf(
    conn: Conn, section_id: int, *, node_type: str, article: str, body: str, ordinance_ref: str, effective_date: date | None
) -> None:
    conn.execute(
        "UPDATE code_sections SET node_type = %s, article = %s, body = %s, ordinance_ref = %s, effective_date = %s, updated_at = now() WHERE id = %s",
        (node_type, article, body, ordinance_ref, effective_date, section_id),
    )


def save_reformatted_text(
    conn: Conn, section_id: int, *, body: str, ordinance_ref: str, effective_date: date | None
) -> Row | None:
    """The new ``updated_at``, or None when there is no such section."""
    return conn.execute(
        "UPDATE code_sections SET body = %s, ordinance_ref = %s, effective_date = %s, updated_at = now() WHERE id = %s RETURNING updated_at",
        (body, ordinance_ref, effective_date, section_id),
    ).fetchone()


def save_text_before_children(
    conn: Conn, section_id: int, *, body: str, ordinance_ref: str, effective_date: date | None
) -> Row | None:
    """Keep only what comes before the sections made from its text. Returns the same as ``save_reformatted_text``."""
    return conn.execute(
        "UPDATE code_sections SET node_type = 'series', body = %s, ordinance_ref = %s, effective_date = %s, updated_at = now() WHERE id = %s RETURNING updated_at",
        (body, ordinance_ref, effective_date, section_id),
    ).fetchone()
