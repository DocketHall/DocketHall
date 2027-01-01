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

"""What staff are asked before a change to the City Code that is hard to take back.

A long import is sent in several requests. Its question gives no number, so that the wording stays the same and one
answer covers every request.
"""
from collections.abc import Collection

from ...subscriptions.announcements import ask_to_show, new_to_public, who_hears, who_is_emailed
from ...saving.ask_first import ask_first
from ...db.rows import Conn, Row
from ...subscriptions import count_recipients
from . import queries
from ...text.words import counted
from .published import TOPIC, publicly_visible_ids, with_all_below

_KEPT = "The text before the change stays in each section's revision history, but putting it back is done by hand, one section at a time."
_NESTED = "This includes every sub-section nested underneath."

# action: the question, what will happen, the button, whether it is red
_BULK: dict[str, tuple[str, str, str, bool]] = {
    "publish": ("Publish {what}?", "The text becomes public on the city website, wherever the chapter and parent section are published too.", "Publish", False),
    "unpublish": ("Set {what} to draft?", "Residents will no longer be able to read the text on the city website.", "Set to Draft", True),
    "split": ("Split {what} into sub-sections?", "Numbered parts of the text become sections of their own, and there is no single step to join them again.", "Split", True),
    "reformat": ("Clean and format {what}?", f"The saved text is rewritten. {_KEPT}", "Clean & Format", True),
    "reextract": (
        "Read the text of the selected sections from PDF again?",
        f"The text in each PDF replaces the saved text, including corrections made here. {_KEPT}", "Replace Text", True,
    ),
    "move_chapter": ("Move {what} to {chapter}?", "The text leaves the chapter it is in now.", "Move", False),
    "delete": ("Delete {what}?", "The text, PDFs, images and revision history are deleted. This cannot be undone.", "Delete", True),
}


def ask_to_change_many(conn: Conn, action: str, section_ids: list[int], *, nested: bool, target_chapter_id: int | None = None, published: Collection[int] = (), also_shown: int = 0) -> None:
    """Ask before one change to all the chosen sections. `published` are those that a "publish" makes public."""
    title, because, button, danger = _BULK[action]
    what = f"{len(section_ids)} selected sections"
    if len(section_ids) == 1:
        only = conn.execute("SELECT section_number, title FROM code_sections WHERE id = %s", (section_ids[0],)).fetchone()
        what = f"section {only['section_number']} ({only['title']})" if only else "1 selected section"
    chapter = conn.execute("SELECT code_prefix, title FROM code_chapters WHERE id = %s", (target_chapter_id,)).fetchone()
    ask_first(
        f"code_{action}",
        title.format(what=what, chapter=f"{chapter['code_prefix']} — {chapter['title']}" if chapter else "another chapter"),
        because=[because, _NESTED if nested else "", _also_shown(also_shown), who_hears(conn, TOPIC, published) if published else ""],
        button=button, danger=danger,
    )


def ask_to_split(number: str, parts: int) -> None:
    ask_first(
        "code_split", f"Split section {number} into {parts} sub-sections?", button="Split", danger=True,
        because="Its numbered parts become sections of their own, and there is no single step to join them again. "
                "Its text as it is saved now stays in its revision history.",
    )


def ask_to_import(*, overwrite: bool, publish: bool) -> None:
    """Ask before an import that replaces text or is public at once. One that only adds drafts can be deleted again."""
    if not overwrite and not publish:
        return
    if overwrite:
        title, button = ("Replace sections and publish the import?", "Replace and Publish") if publish else ("Replace sections that are already here?", "Replace Text")
    else:
        title, button = "Publish the sections you import?", "Import and Publish"
    ask_first(
        "code_import", title, button=button, danger=overwrite,
        because=[
            f"A section with the same number gets the imported text. {_KEPT}" if overwrite else "Sections that are already here stay as they are.",
            "Residents can read what is imported at once. Subscribers are not emailed." if publish else "",
        ],
    )


def ask_to_sync(sections: int, *, only_empty: bool, rewrites: bool) -> None:
    """Ask before linked PDFs are read, unless there are none or that only fills sections that have no text."""
    if not sections or (only_empty and not rewrites):
        return
    ask_first(
        "code_sync", "Read the linked PDFs into the City Code?", button="Read PDFs", danger=True,
        because=[
            "Sections without text get it from their PDFs." if only_empty
            else "The text in each PDF replaces the saved text, including corrections made here.",
            "Text that is here already is cleaned up, and split into sub-sections where it has numbered parts." if rewrites else "",
            _KEPT,
        ],
    )


def _also_shown(count: int) -> str:
    """Sections that were published already, but hidden with the section above them."""
    return f"{counted(count, 'published section')} under it {'becomes' if count == 1 else 'become'} public too." if count else ""


def ask_to_show_section(conn: Conn, section: dict, *, emails: bool) -> None:
    """Ask before an edit that makes a section public, or that emails subscribers about a public one. Call it after the change."""
    added = section["announce"] == "added"
    emails_now = emails and count_recipients(conn, TOPIC) > 0
    if added:
        emails_now = emails_now and bool(new_to_public(conn, TOPIC, [section["id"]]))
    elif not (section["announce"] and emails_now):
        return
    name = f"section {section['section_number']} ({section['title']})"
    family = with_all_below(conn, [section["id"]]) if added else []
    ask_first(
        "code_publish", f"Publish {name}?" if added else f"Email subscribers about {name}?",
        because=[
            "Anyone can then read it on the city's website." if added else "", _also_shown(len(publicly_visible_ids(conn, family) - {section["id"]})),
            "Subscribers are not emailed." if not emails else who_hears(conn, TOPIC, [section["id"]]) if added else who_is_emailed(conn, TOPIC),
        ],
        button=("Publish and Email" if emails_now else "Publish") if added else "Save and Email",
    )


def ask_to_show_chapter(conn: Conn, chapter: dict | Row) -> None:
    """Ask before a hidden chapter becomes public with its sections. Call it after the change."""
    shown = len(publicly_visible_ids(conn, queries.section_ids(conn, chapter["id"])))
    ask_to_show(
        f"chapter {chapter['code_prefix']} ({chapter['title']})", shown, "section", verb="Publish",
        because=["Subscribers are not emailed."] if shown else [],
    )
