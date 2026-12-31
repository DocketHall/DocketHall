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

from datetime import date
from collections.abc import Iterator
from dataclasses import dataclass, replace
from typing import Any, Literal

from fastapi import HTTPException
from pydantic import ValidationError

from ...values.dates import day_text, parse_optional_date
from ...values.web_addresses import web_address
from ...db import pool
from ...db.rows import Conn, Row
from .models import ChapterIn, SectionIn
from .published import section_publicly_visible
from .services import norm_node_type, require_printable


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
    effective_date: date | None
    summary: str
    source_pdf_url: str
    children: list[dict]
    source_filename: str
    source_ref: str
    text_incomplete: bool


# A heading read from a PDF can be a whole paragraph, so these are shortened. The section form has the same limits.
_MAX_TITLE_CHARS = 300
_MAX_ARTICLE_CHARS = 200
_MAX_CHAPTER_TITLE_CHARS = 250


def _shortened(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _limit_problem(exc: ValidationError) -> str:
    error = exc.errors()[0]
    field = str(error["loc"][0]).replace("_", " ")
    limit = error.get("ctx", {}).get("max_length")
    if limit is None:
        return f"the {field} is not valid"
    return f"the {field} is {len(error['input']):,} characters long, and at most {limit:,} are allowed"


def incoming_chapter(ch: dict) -> tuple[str, str]:
    """The prefix and title of a new chapter, held to the limits of the chapter form."""
    prefix = str(ch.get("code_prefix") or "").strip() or "General"
    title = _shortened(str(ch.get("title") or "").strip() or "City Code", _MAX_CHAPTER_TITLE_CHARS)
    try:
        ChapterIn(code_prefix=prefix, title=title, description="")
    except ValidationError as exc:
        raise HTTPException(status_code=400, detail=f"Chapter {_shortened(prefix, 64)}: {_limit_problem(exc)}.") from exc
    return prefix, title


def _require_section_limits(section: IncomingSection, number: str) -> None:
    """Hold an imported section to the limits of the section form, so that staff can edit it afterwards."""
    name = f"Section {_shortened(number, 64)}"
    try:
        SectionIn(
            chapter_id=0, section_number=number, title=section.title, node_type=section.node_type, article=section.article,
            summary=section.summary, body=section.body, ordinance_ref=section.ordinance_ref,
            effective_date=day_text(section.effective_date), source_pdf_url=section.source_pdf_url,
        )
        require_printable(section.body)
    except ValidationError as exc:
        detail = f"{name}: {_limit_problem(exc)}. Shorten it or split the section, then import again."
        raise HTTPException(status_code=400, detail=detail) from exc
    except HTTPException as exc:
        raise HTTPException(status_code=exc.status_code, detail=f"{name}: {exc.detail}") from exc


def incoming_section(sec: dict, number: str, warnings: list[str]) -> IncomingSection:
    """The section with its values cleaned. Refused when it breaks a limit; ``warnings`` names a shortened title."""
    def text(key: str) -> str:
        return str(sec.get(key) or "").strip()

    children = sec.get("children")
    title = text("title") or f"Section {number}"
    if len(title) > _MAX_TITLE_CHARS:
        warnings.append(
            f"Section {_shortened(number, 64)}: the title was shortened to {_MAX_TITLE_CHARS} characters. Compare it with the PDF."
        )
    section = IncomingSection(
        title=_shortened(title, _MAX_TITLE_CHARS),
        node_type=norm_node_type(sec.get("node_type") or ("series" if children else "section")),
        article=_shortened(text("article"), _MAX_ARTICLE_CHARS),
        body=text("body"),
        ordinance_ref=text("ordinance_ref"),
        effective_date=parse_optional_date(text("effective_date"), f"Section {_shortened(number, 64)}: “{{value}}” is not a date"),
        summary=text("summary"),
        source_pdf_url=web_address(str(sec.get("source_pdf_url") or ""), "source_pdf_url"),
        children=children if isinstance(children, list) else [],
        source_filename=_shortened(str(sec.get("source_filename", "upload.pdf")), 255),
        source_ref=str(sec.get("source_ref") or ""),
        text_incomplete=bool(sec.get("text_incomplete")),
    )
    _require_section_limits(section, number)
    return section


def _numbered(nodes: list[dict], parent_number: str = "", source: str = "") -> Iterator[tuple[str, str]]:
    """Every section number the import would save, at any level, with the file it comes from."""
    for node in nodes:
        number = str(node.get("section_number") or "").strip()
        if not number:
            continue
        if number.lower() == parent_number.lower():
            number = f"{number}-sub"  # as in find_section
        file = str(node.get("source_filename") or source)
        yield number, file
        children = node.get("children")
        yield from _numbered(children if isinstance(children, list) else [], number, file)


def require_distinct_numbers(chapters: list[dict], *, one_chapter: bool) -> None:
    """Refuse an import where two sections of a chapter have the same number, because the second would replace the first."""
    seen: dict[tuple[str, str], list[tuple[str, str]]] = {}
    for ch in chapters:
        chapter = "" if one_chapter else str(ch.get("code_prefix") or "General").strip().lower()
        for number, file in _numbered(ch.get("sections") or []):
            seen.setdefault((chapter, number.lower()), []).append((number, file))
    clashes = [found for found in seen.values() if len(found) > 1]
    if not clashes:
        return
    names = [
        f"{_shortened(found[0][0], 64)} is there {len(found)} times"
        + (f" ({', '.join(files)})" if (files := list(dict.fromkeys(file for _, file in found if file))) else "")
        for found in clashes[:10]
    ]
    more = f"; and {len(clashes) - 10} more" if len(clashes) > 10 else ""
    raise HTTPException(
        status_code=409,
        detail=f"Nothing was saved, because sections have the same number: {'; '.join(names)}{more}. "
        "In the preview, renumber or remove all but one of each.",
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


def merged_values(section: IncomingSection, existing: Row) -> dict[str, Any]:
    """What a section holds after the import: what was read, or what it has now where nothing was."""
    keeps_title = existing["title"] and section.title.startswith("Section ")
    return {
        "title": existing["title"] if keeps_title else section.title,
        "article": section.article or existing["article"] or "",
        "body": section.body if (section.children or section.body) else (existing["body"] or ""),
        "ordinance_ref": section.ordinance_ref or existing["ordinance_ref"] or "",
        "effective_date": section.effective_date or existing["effective_date"],
        "source_pdf_url": section.source_pdf_url or existing["source_pdf_url"] or "",
    }
