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

"""Bulk import, step 2: which chapter and section of the code each one that was read belongs to."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, Literal

from fastapi import HTTPException

from ...db import pool
from ...rows import Conn, Row
from .published import section_publicly_visible
from .services import norm_node_type, validate_optional_source_pdf_url


def resolve_target_chapter(target_chapter_id: int | None) -> dict | None:
    """The chapter that staff chose for everything imported, if they chose one."""
    if target_chapter_id is None:
        return None
    with pool.connection() as conn:
        crow = conn.execute(
            "SELECT id, code_prefix, title FROM code_chapters WHERE id = %s",
            (target_chapter_id,),
        ).fetchone()
    if not crow:
        raise HTTPException(status_code=404, detail="Target chapter not found")
    return {"id": crow["id"], "code_prefix": crow["code_prefix"], "title": crow["title"]}


def chapters_by_prefix(conn: Conn) -> dict[str, int]:
    """The id of each chapter, by its prefix in lower case."""
    return {
        r["code_prefix"].strip().lower(): r["id"]
        for r in conn.execute("SELECT id, code_prefix FROM code_chapters").fetchall()
    }


@dataclass(frozen=True)
class IncomingSection:
    """A section to import, with its values cleaned."""

    title: str
    node_type: str
    article: str
    body: str
    ordinance_ref: str
    effective_date: str
    summary: str
    source_pdf_url: str
    children: list[dict]
    source_filename: Any
    source_ref: str
    text_incomplete: bool


def incoming_section(sec: dict, number: str) -> IncomingSection:
    def text(key: str) -> str:
        return str(sec.get(key) or "").strip()

    children = sec.get("children")
    return IncomingSection(
        title=text("title") or f"Section {number}",
        node_type=norm_node_type(sec.get("node_type") or ("series" if children else "section")),
        article=text("article"),
        body=text("body"),
        ordinance_ref=text("ordinance_ref"),
        effective_date=text("effective_date"),
        summary=text("summary"),
        source_pdf_url=validate_optional_source_pdf_url(str(sec.get("source_pdf_url") or "")),
        children=children if isinstance(children, list) else [],
        source_filename=sec.get("source_filename", "upload.pdf"),
        source_ref=str(sec.get("source_ref") or ""),
        text_incomplete=bool(sec.get("text_incomplete")),
    )


def _section_numbered(conn: Conn, chap_id: int, number: str) -> Row | None:
    return conn.execute(
        "SELECT id, parent_id, node_type, title, article, body, ordinance_ref, effective_date, object_key, source_pdf_url "
        "FROM code_sections WHERE chapter_id = %s AND LOWER(section_number) = LOWER(%s)",
        (chap_id, number),
    ).fetchone()


def find_section(conn: Conn, chap_id: int, number: str, parent_id: int | None) -> tuple[str, Row | None]:
    """The number to save a section under, and the section that already has it."""
    existing = _section_numbered(conn, chap_id, number)
    if existing and existing["id"] == parent_id:
        # A child with its parent's number
        number = f"{number}-sub"
        existing = _section_numbered(conn, chap_id, number)
    return number, existing


def what_to_do(
    conn: Conn, existing: Row, overwrite_existing: bool, is_published: bool
) -> Literal["skip", "keep_public", "update"]:
    """What the import does with a section the code already has."""
    if not overwrite_existing:
        return "skip"
    if not is_published and section_publicly_visible(conn, existing["id"]):
        # Importing without publishing must not change what the public already reads
        return "keep_public"
    return "update"


def without_text(section: IncomingSection, existing: Row) -> IncomingSection:
    """The section with nothing that would replace the text it has now."""
    return replace(section, body="", children=[], node_type=existing["node_type"])


def merged_values(section: IncomingSection, existing: Row) -> dict[str, str]:
    """What a section holds after the import: what was read, or what it has now where nothing was."""
    keeps_title = existing["title"] and section.title.startswith("Section ")
    return {
        "title": existing["title"] if keeps_title else section.title,
        "article": section.article or existing["article"] or "",
        "body": section.body if (section.children or section.body) else (existing["body"] or ""),
        "ordinance_ref": section.ordinance_ref or existing["ordinance_ref"] or "",
        "effective_date": section.effective_date or existing["effective_date"] or "",
        "source_pdf_url": section.source_pdf_url or existing["source_pdf_url"] or "",
    }
