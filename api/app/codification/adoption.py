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

"""Putting adopted ordinance text into the City Code."""
from __future__ import annotations

from typing import NamedTuple

from fastapi import HTTPException

from ..rows import Conn, returned_row


class AdoptedText(NamedTuple):
    chapter_id: int
    section_number: str
    # Blank keeps the section's current title or text. A new section needs text, and may use `new_title`.
    title: str
    new_title: str
    body: str
    ordinance_number: str
    effective_date: str
    change_summary: str
    # For a section that exists; None leaves it as it is.
    is_published: bool | None
    publish_new: bool


def adopt_into_code(conn: Conn, text: AdoptedText, *, edited_by: str) -> tuple[int, str]:
    """Update the section, or create it, and keep the change in its history. Returns its ID and what was done."""
    if not conn.execute("SELECT id FROM code_chapters WHERE id = %s", (text.chapter_id,)).fetchone():
        raise HTTPException(status_code=404, detail="Code chapter not found")
    existing = conn.execute(
        "SELECT id, body, is_published FROM code_sections WHERE chapter_id = %s AND section_number = %s",
        (text.chapter_id, text.section_number),
    ).fetchone()
    if existing:
        section_id, previous_body = existing["id"], existing["body"]
        new_body = text.body or previous_body
        conn.execute(
            "UPDATE code_sections SET title = COALESCE(NULLIF(%s, ''), title), "
            "body = %s, ordinance_ref = %s, effective_date = %s, is_published = %s, updated_at = now() "
            "WHERE id = %s",
            (
                text.title, new_body, text.ordinance_number, text.effective_date,
                existing["is_published"] if text.is_published is None else text.is_published, section_id,
            ),
        )
        action = "updated"
    else:
        if not text.body:
            raise HTTPException(status_code=400, detail="Enter the adopted code text for a new section")
        previous_body, new_body = "", text.body
        section_id = returned_row(conn.execute(
            "INSERT INTO code_sections "
            "(chapter_id, node_type, section_number, title, body, ordinance_ref, effective_date, is_published) "
            "VALUES (%s, 'section', %s, %s, %s, %s, %s, %s) RETURNING id",
            (
                text.chapter_id, text.section_number, text.title or text.new_title, text.body, text.ordinance_number,
                text.effective_date, text.publish_new,
            ),
        ))["id"]
        action = "created"
    conn.execute(
        "INSERT INTO code_revisions "
        "(section_id, ordinance_number, effective_date, change_summary, previous_body, new_body, edited_by) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s)",
        (section_id, text.ordinance_number, text.effective_date, text.change_summary, previous_body, new_body, edited_by),
    )
    return section_id, action
