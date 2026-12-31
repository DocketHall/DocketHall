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

from fastapi import HTTPException

from ...subscriptions.announcements import who_hears, who_is_emailed
from ...saving.ask_first import ask_first
from ...registry.offers import AdoptedText, CodeAdoption
from ...db.rows import Conn, returned_row
from .queries import insert_revision
from .published import TOPIC, note_visible, section_publicly_visible, with_all_below
from .services import announce_section_update, require_number_free, require_text_to_publish


def _ask(number: str, *, replaces: bool, visible: bool, new: bool, told: str) -> None:
    """Ask before a vote changes the law that residents read: the meeting's page does not show the section it changes."""
    if replaces or visible:
        ask_first(
            "adopt", f"Adopt this into City Code § {number}?", button="Adopt",
            because=[
                "The text you entered replaces the section's text. The old text stays in its revisions." if replaces else "",
                f"The {'new ' if new else ''}section is public, so residents see this at once." if visible else "",
                told,
            ],
        )


def adopt_into_code(conn: Conn, text: AdoptedText, *, edited_by: str) -> tuple[int, str]:
    """Update the section, or create it, and keep the change in its history. Returns its ID and what was done."""
    if not conn.execute("SELECT id FROM code_chapters WHERE id = %s", (text.chapter_id,)).fetchone():
        raise HTTPException(status_code=404, detail="Code chapter not found")
    existing = conn.execute(
        "SELECT id, body, is_published FROM code_sections WHERE chapter_id = %s AND section_number = %s",
        (text.chapter_id, text.section_number),
    ).fetchone()
    was_visible = existing is not None and section_publicly_visible(conn, existing["id"])
    if existing:
        section_id, previous_body = existing["id"], existing["body"]
        note_visible(conn, with_all_below(conn, [section_id]))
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
        require_number_free(conn, text.section_number, text.chapter_id)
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
    insert_revision(conn, {
        "section_id": section_id, "ordinance_number": text.ordinance_number, "effective_date": text.effective_date,
        "change_summary": text.change_summary, "previous_body": previous_body, "new_body": new_body, "edited_by": edited_by,
    })
    if text.is_published:
        require_text_to_publish(conn, section_id)
    visible = section_publicly_visible(conn, section_id)
    # Asking undoes what was just saved, so the question can say how it would be.
    told = who_is_emailed(conn, TOPIC) if was_visible else who_hears(conn, TOPIC, [section_id])
    _ask(
        text.section_number, replaces=bool(previous_body.strip()) and new_body != previous_body, visible=visible,
        new=not existing, told=told if visible else "",
    )
    # Subscribers hear of it as they do of an edit made in the City Code editor.
    if visible:
        saved = returned_row(conn.execute("SELECT section_number, title FROM code_sections WHERE id = %s", (section_id,)))
        announce_section_update(
            {"id": section_id, **saved, "announce": "updated" if was_visible else "added"}, conn=conn,
        )
    return section_id, action


CODE_ADOPTION = CodeAdoption(adopt=adopt_into_code)
