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

"""The rules for changing chapters and sections of the City Code.

``add_chapter``, ``add_section`` and ``edit_section`` also serve the AI assistant, so they check demo mode
and record the change themselves. For the others the routes do both.
"""
from __future__ import annotations

from datetime import datetime
from urllib.parse import quote, urlsplit

from fastapi import HTTPException
from psycopg.errors import ForeignKeyViolation, UniqueViolation

from ...audit import record_audit
from ...auth.config import require_not_demo_mode
from ...db import pool
from ...field_errors import field_error
from ...rows import Conn, Row
from ...storage import remove_storage_objects
from ...subscriptions import notify_topic_subscribers
from . import queries
from .body_html import table_problem
from .models import ChapterIn, ChapterPatch, SectionIn, SectionPatch
from .pictures import collect_section_image_keys, image_alt_warnings
from .published import section_publicly_visible
from .schema import _ALLOWED_NODE_TYPES

# A whole code can be published at once, and nobody reads a list that long in an email.
MAX_ANNOUNCED_SECTIONS = 20

_SECTION_EDITABLE = frozenset(queries.SECTION_COLS) - {"id", "chapter_id", "object_key", "updated_at"}
_SECTION_TEXT_FIELDS = (
    "section_number", "article", "title", "summary", "body", "ordinance_ref", "effective_date",
)


# ------------------------------------------------------------------ checks


def validate_optional_source_pdf_url(raw: str) -> str:
    """Validate optional source_pdf_url (must be empty or a clean http/https URL)."""
    val = (raw or "").strip()
    if not val:
        return ""
    if len(val) > 2000:
        raise HTTPException(status_code=400, detail="Source PDF URL is too long")
    if any(ord(c) < 32 or c == "\x7f" for c in val) or "\\" in val or "%5c" in val.lower():
        raise HTTPException(status_code=400, detail="Invalid source PDF URL")
    if any(ch.isspace() for ch in val):
        raise HTTPException(status_code=400, detail="Invalid source PDF URL")
    parsed = urlsplit(val)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        raise HTTPException(status_code=400, detail="Source PDF URL must use http:// or https://")
    return val


def require_printable(body: str) -> str:
    """The text itself, refused when a table in it is too big to print, so that the city code's PDFs can be made."""
    if problem := table_problem(body):
        raise HTTPException(status_code=400, detail=problem)
    return body


def require_text_to_publish(conn: Conn, section_id: int) -> None:
    """Refuse a published section that would show residents nothing: no text, no PDF and nothing under it."""
    if queries.sections_without_text(conn, [section_id]):
        raise field_error("Add the section's text or its PDF before you publish it.", "body")


def norm_node_type(val: str | None) -> str:
    clean = (val or "section").strip().lower()
    return clean if clean in _ALLOWED_NODE_TYPES else "section"


def validate_parent_ref(conn: Conn, chapter_id: int, section_id: int | None, parent_id: int | None) -> None:
    if parent_id is None:
        return
    if section_id is not None and parent_id == section_id:
        raise HTTPException(status_code=400, detail="Section cannot be its own parent")
    seen: set[int] = set()
    cur_pid: int | None = parent_id
    while cur_pid is not None:
        if cur_pid in seen or (section_id is not None and cur_pid == section_id):
            raise HTTPException(status_code=400, detail="Parent assignment would create a hierarchy cycle")
        seen.add(cur_pid)
        prow = queries.place_of_section(conn, cur_pid)
        if not prow:
            raise HTTPException(status_code=404, detail="Parent section not found")
        if prow["chapter_id"] != chapter_id:
            raise HTTPException(status_code=400, detail="Parent section must belong to the same chapter")
        cur_pid = prow["parent_id"]


def require_unchanged(stored_updated_at, expected: str | None) -> None:
    """Refuse (409) an edit based on an older copy of the section. ``expected`` is the updated_at the editor loaded."""
    if not expected:
        return
    try:
        if datetime.fromisoformat(expected) == stored_updated_at:
            return
    except ValueError:
        pass
    raise HTTPException(
        status_code=409,
        detail="Someone else changed this section after you opened it. Reload it to see their version, then make your changes again.",
    )


def require_number_free(conn: Conn, section_number: str, chapter_id: int) -> None:
    """Refuse a section number that another chapter uses. The database refuses one the same chapter has."""
    prefix = queries.other_chapter_using_number(conn, section_number, chapter_id)
    if prefix is not None:
        raise HTTPException(
            status_code=409,
            detail=f"Section number '{section_number}' already exists in chapter {prefix}. Give this section its own number.",
        )


# ------------------------------------------------------------------ chapters


def _chapter_answer(row: Row) -> dict:
    return {
        "id": row["id"], "code_prefix": row["code_prefix"], "title": row["title"], "description": row["description"],
        "sort_order": row["sort_order"], "is_published": bool(row["is_published"]),
    }


def add_chapter(body: ChapterIn, user: dict) -> dict:
    """Add a chapter to the City Code."""
    require_not_demo_mode("Creating code chapters")
    prefix = body.code_prefix.strip()
    title = body.title.strip()
    if not prefix or not title:
        raise HTTPException(status_code=400, detail="Code prefix and title are required")
    with pool.connection() as conn:
        try:
            row = queries.insert_chapter(conn, {
                "code_prefix": prefix, "title": title, "description": body.description.strip(),
                "sort_order": body.sort_order, "is_published": body.is_published,
            })
        except UniqueViolation:
            raise HTTPException(status_code=409, detail=f"Chapter prefix '{prefix}' already exists") from None
    record_audit(user["username"], "codification.chapter_created", "code_chapters", row["id"], f"Created chapter {row['code_prefix']}: {row['title']}")
    return _chapter_answer(row)


def change_chapter(chapter_id: int, body: ChapterPatch) -> dict:
    """Change the fields that were given."""
    changes = {
        key: value.strip() if isinstance(value, str) else value
        for key, value in body.model_dump(exclude_none=True).items()
    }
    with pool.connection() as conn:
        try:
            row = queries.update_chapter(conn, chapter_id, changes)
        except UniqueViolation:
            raise HTTPException(status_code=409, detail="Chapter prefix already exists") from None
        if not row:
            raise HTTPException(status_code=404, detail="Chapter not found")
    return _chapter_answer(row)


def _remove_files(sections: list[Row]) -> None:
    """Remove the stored PDFs and pictures of sections that are gone."""
    keys = [r["object_key"] for r in sections if r["object_key"]]
    keys.extend(collect_section_image_keys([r["id"] for r in sections]))
    if keys:
        remove_storage_objects(keys)


def remove_chapter(chapter_id: int) -> Row:
    """Delete a chapter with its sections and their files. Returns what it was called."""
    with pool.connection() as conn, conn.transaction():
        if not queries.lock_chapter(conn, chapter_id):
            raise HTTPException(status_code=404, detail="Chapter not found")
        sections = queries.lock_sections_in_chapter(conn, chapter_id)
        removed = queries.delete_chapter(conn, chapter_id)
    _remove_files(sections)
    return removed


# ------------------------------------------------------------------ sections


def add_section(body: SectionIn, user: dict) -> dict:
    """Add a section to the City Code, and tell subscribers if residents can see it."""
    require_not_demo_mode("Creating code sections")
    sec_num = body.section_number.strip()
    title = body.title.strip()
    if not sec_num or not title:
        raise HTTPException(status_code=400, detail="Section number and title are required")
    values = {
        "chapter_id": body.chapter_id, "parent_id": body.parent_id, "node_type": norm_node_type(body.node_type),
        "section_number": sec_num, "article": body.article.strip(), "title": title, "summary": body.summary.strip(),
        "body": body.body.strip(), "ordinance_ref": body.ordinance_ref.strip(),
        "effective_date": body.effective_date.strip(),
        "source_pdf_url": validate_optional_source_pdf_url(body.source_pdf_url),
        "sort_order": body.sort_order, "is_published": body.is_published,
    }
    require_printable(body.body)
    with pool.connection() as conn, conn.transaction():
        validate_parent_ref(conn, body.chapter_id, None, body.parent_id)
        if values["node_type"] == "section":
            require_number_free(conn, sec_num, body.chapter_id)
        try:
            row = queries.insert_section(conn, values)
        except UniqueViolation:
            raise HTTPException(status_code=409, detail=f"Section number '{sec_num}' already exists in this chapter") from None
        except ForeignKeyViolation:
            raise HTTPException(status_code=404, detail="Chapter not found") from None
        queries.insert_revision(conn, {
            "section_id": row["id"], "ordinance_number": values["ordinance_ref"], "effective_date": values["effective_date"],
            "change_summary": "Section created", "new_body": values["body"], "edited_by": user["username"],
        })
        if body.is_published:
            require_text_to_publish(conn, row["id"])
        if section_publicly_visible(conn, row["id"]):
            announce_section_update({"section_number": sec_num, "title": title, "announce": "added"}, conn=conn)
    record_audit(user["username"], "codification.section_created", "code_sections", row["id"], f"Created section {sec_num}: {title}")
    return {"id": row["id"], "section_number": sec_num, "title": title, "parent_id": body.parent_id, "node_type": values["node_type"],
            "is_published": body.is_published, "updated_at": row["updated_at"].isoformat(),
            "warnings": image_alt_warnings(body.body)}


def _changed_values(current: dict, changes: dict) -> dict:
    """The new values, cleaned up, of the fields that differ from what is stored."""
    updates: dict = {}
    for key, val in changes.items():
        # A null means "not supplied" everywhere except parent_id, where it moves the section to the top level
        if key not in _SECTION_EDITABLE or (val is None and key != "parent_id"):
            continue
        if key == "node_type":
            val = norm_node_type(val)
        elif key == "source_pdf_url":
            val = validate_optional_source_pdf_url(val)
        elif isinstance(val, str):
            val = val.strip()
        if key in ("section_number", "title") and not val:
            raise HTTPException(status_code=400, detail="Section number and title are required")
        if val != current[key]:
            updates[key] = val
    if "body" in updates:
        require_printable(updates["body"])
    return updates


def _announcement(was_visible: bool, now_visible: bool, text_changed: bool) -> str:
    if not now_visible:
        return ""
    if not was_visible:
        return "added"
    return "updated" if text_changed else ""


def apply_section_update(conn: Conn, section_id: int, changes: dict, user: dict) -> dict:
    """Apply a partial edit to a code section. Shared by the REST route and the AI assistant.

    ``changes`` holds only the fields being edited, plus optional ``change_summary`` and
    ``expected_updated_at``. Call it inside a transaction. A revision is written only when legal text
    changed or a summary was given, and an edit that changes nothing leaves the row untouched.
    Returns the section as the API presents it, with ``changed_fields`` and ``announce`` added; after
    the transaction commits, record the audit entry and pass the result to ``announce_section_update``.

    Raises HTTPException (400, 404, or 409 when ``expected_updated_at`` is stale) and lets psycopg's
    UniqueViolation through when the section number is taken.
    """
    if "parent_id" in changes:
        queries.lock_chapter_of(conn, section_id)
    cur = queries.section(conn, section_id, for_update=True)
    if not cur:
        raise HTTPException(status_code=404, detail="Section not found")
    require_unchanged(cur["updated_at"], changes.get("expected_updated_at"))
    updates = _changed_values(cur, changes)
    # Sections that already share a number can still be edited, so that one of them can be renumbered.
    renumbered = "section_number" in updates and updates["section_number"].lower() != cur["section_number"].strip().lower()
    if (renumbered or "node_type" in updates) and updates.get("node_type", cur["node_type"] or "section") == "section":
        require_number_free(conn, updates.get("section_number", cur["section_number"]), cur["chapter_id"])
    if "parent_id" in updates:
        validate_parent_ref(conn, cur["chapter_id"], section_id, updates["parent_id"])

    was_visible = section_publicly_visible(conn, section_id)
    new = cur
    if updates:
        queries.update_section(conn, section_id, updates)
        new = queries.section(conn, section_id) or cur
    # A section that was published empty before this rule can still get a new title or number.
    if new["is_published"] and any(key in updates for key in ("is_published", "body", "source_pdf_url", "node_type")):
        require_text_to_publish(conn, section_id)
    summary = str(changes.get("change_summary") or "").strip()
    text_changed = any(k in updates for k in _SECTION_TEXT_FIELDS)
    published_change = ("Published" if new["is_published"] else "Unpublished") if "is_published" in updates else ""
    if text_changed or summary or published_change:
        queries.insert_revision(conn, {
            "section_id": section_id, "ordinance_number": new["ordinance_ref"], "effective_date": new["effective_date"],
            "change_summary": " — ".join(part for part in (summary or ("Section updated" if text_changed else ""), published_change) if part),
            # A change of nothing but visibility keeps no copy of the text.
            "previous_body": cur["body"] if text_changed or summary else "",
            "new_body": new["body"] if text_changed or summary else "",
            "edited_by": user["username"],
        })
    out = {k: new[k] for k in queries.SECTION_COLS if k != "object_key"}
    out.update(
        node_type=new["node_type"] or "section",
        article=new["article"] or "",
        has_uploaded_pdf=bool(new["object_key"]),
        updated_at=new["updated_at"].isoformat() if new["updated_at"] else None,
        changed_fields=sorted(updates),
        announce=_announcement(was_visible, section_publicly_visible(conn, section_id), text_changed),
    )
    return out


def _code_link(number: str) -> str:
    """The City Code page of a section or chapter."""
    return f"/#codification/{quote(number, safe='')}"


def announce_section_update(section: dict, *, conn: Conn | None = None) -> None:
    """Tell City Code subscribers about an edit residents can see. Call after the edit has committed."""
    if not section.get("announce"):
        return
    label = f"§ {section['section_number']} — {section['title']}"
    added = section["announce"] == "added"
    notify_topic_subscribers(
        "codification",
        f"[DocketHall] City Code {'Added' if added else 'Updated'}: {label}",
        f"Municipal Code Section {section['section_number']} ({section['title']}) "
        f"{'has been published' if added else 'was updated'}.",
        link_path=_code_link(section["section_number"]),
        conn=conn,
    )


def announce_published_sections(conn: Conn, section_ids: set[int]) -> None:
    """Tell City Code subscribers, in one message, about sections that were published together."""
    if not section_ids:
        return
    rows = conn.execute(
        "SELECT s.section_number, s.title, c.code_prefix FROM code_sections s JOIN code_chapters c ON c.id = s.chapter_id "
        "WHERE s.id = ANY(%s) ORDER BY s.chapter_id, s.sort_order, s.section_number, s.id",
        (sorted(section_ids),),
    ).fetchall()
    if len(rows) == 1:
        announce_section_update({**rows[0], "announce": "added"}, conn=conn)
        return
    lines = [f"- § {r['section_number']} — {r['title']}" for r in rows[:MAX_ANNOUNCED_SECTIONS]]
    chapters = {r["code_prefix"] for r in rows}
    if len(rows) > len(lines):
        lines.append(f"- and {len(rows) - len(lines)} more")
    notify_topic_subscribers(
        "codification",
        f"[DocketHall] City Code Added: {len(rows)} sections",
        f"{len(rows)} Municipal Code sections have been published:\n\n" + "\n".join(lines),
        link_path=_code_link(chapters.pop()) if len(chapters) == 1 else "/#codification",
        conn=conn,
    )


def edit_section(section_id: int, body: SectionPatch, user: dict) -> dict:
    """Save an edit to a code section, tell subscribers, and record it."""
    require_not_demo_mode("Updating code sections")
    changes = body.model_dump(include=body.model_fields_set)
    try:
        with pool.connection() as conn, conn.transaction():
            section = apply_section_update(conn, section_id, changes, user)
            emailed = bool(section["announce"]) and body.notify_subscribers
            if emailed:
                announce_section_update(section, conn=conn)
    except UniqueViolation:
        raise HTTPException(status_code=409, detail="Section number already exists in this chapter") from None
    if section["changed_fields"]:
        record_audit(
            user["username"], "codification.section_updated", "code_sections", section_id,
            f"Updated section {section['section_number']}: {section['title']}",
        )
    result = {k: v for k, v in section.items() if k != "announce"}
    result["warnings"] = image_alt_warnings(result.get("body"))
    result["subscribers_emailed"] = emailed
    return result


def remove_section(section_id: int) -> Row:
    """Delete a section with everything under it and their files. Returns what it was called."""
    with pool.connection() as conn, conn.transaction():
        chapter_id = queries.lock_section(conn, section_id)
        if chapter_id is None:
            raise HTTPException(status_code=404, detail="Section not found")
        queries.lock_chapter(conn, chapter_id)
        sections = queries.section_and_descendants(conn, section_id)
        removed = queries.delete_section(conn, section_id)
    _remove_files(sections)
    return removed
