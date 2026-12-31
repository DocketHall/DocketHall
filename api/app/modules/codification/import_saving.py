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

"""Bulk import, step 3: save the chapters and sections, with their history and their PDFs."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
import hashlib
import io
import uuid

from fastapi import HTTPException

from ...registry.file_use import remove_unused_files
from ...pdf_accessibility import companions as pdf_companions
from ...pdf_accessibility.companions import mark_companion_stale_if_changed
from ...db.rows import Conn, Row, returned_row
from ...storage import document_bucket, document_storage, staged_object
from ...tenancy import tenant_object_key
from .queries import insert_revision
from .import_matching import (
    IncomingSection,
    chapters_by_prefix,
    find_section,
    incoming_chapter,
    incoming_section,
    merged_values,
    require_distinct_numbers,
    what_to_do,
    without_text,
)
from .published import section_publicly_visible
from .services import validate_parent_ref
from ...text.words import counted

_MAX_TREE_DEPTH = 10
_MAX_TREE_NODES = 2000


def new_stats(warnings: list[str]) -> dict:
    """What the import did. Names that start with ``_`` are for the import itself; see ``public_stats``."""
    return {
        "chapters_created": 0,
        "sections_created": 0,
        "sections_updated": 0,
        "sections_skipped": 0,
        "children_created": 0,
        "children_updated": 0,
        "warnings": warnings,
    }


def public_stats(stats: dict) -> dict:
    return {k: v for k, v in stats.items() if not k.startswith("_")}


@contextmanager
def source_pdfs(stats: dict, pdf_by_ref: dict[str, tuple[str, bytes]], failing_pdfs_reason: str) -> Iterator[None]:
    """Let the sections saved inside have their PDFs. New files go if saving fails, and replaced ones if it works."""
    old_keys: list[str] = []
    with ExitStack() as stack:
        storage_client = document_storage()
        bucket = document_bucket()

        def _stage_pdf(raw_name: str, raw_bytes: bytes) -> str:
            obj_key = tenant_object_key(f"codification/bulk/{uuid.uuid4().hex[:12]}_{raw_name}")
            return stack.enter_context(
                staged_object(storage_client, bucket, obj_key, io.BytesIO(raw_bytes), length=len(raw_bytes), content_type="application/pdf")
            )

        stats.update({
            "_pdf_by_ref": pdf_by_ref,
            "_stage_pdf": _stage_pdf,
            "_old_keys": old_keys,
            "_failing_pdfs_reason": failing_pdfs_reason,
        })
        yield
    if old_keys:
        remove_unused_files(old_keys)


def _attach_source_pdf(
    conn: Conn,
    sec_id: int,
    sec_num: str,
    source_ref: str,
    old_key: str,
    user: dict,
    stats: dict,
) -> str:
    """Attach the uploaded PDF a section was parsed from, applying the same policy as a direct PDF upload.

    Answers with why it was not attached, or nothing when it was.
    """
    pdf = (stats.get("_pdf_by_ref") or {}).get(source_ref)
    if pdf is None:
        return f"Section {sec_num}: imported without its original PDF because the file was not included."
    fname, raw = pdf
    try:
        check = pdf_companions.enforce_pdf_upload_policy(
            conn, user, "codification", sec_id, raw, filename=fname, reason=stats.get("_failing_pdfs_reason", "")
        )
    except HTTPException as exc:
        return f"Section {sec_num}: text imported, but {fname} was not attached. {exc.detail}"
    new_key = stats["_stage_pdf"](fname, raw)
    conn.execute("UPDATE code_sections SET object_key = %s WHERE id = %s", (new_key, sec_id))
    pdf_companions.record_override(conn, user, "codification", sec_id, check)
    mark_companion_stale_if_changed(conn, "codification", sec_id, hashlib.sha256(raw).hexdigest())
    stats["_old_keys"] += pdf_companions.forget_originals(conn, "codification", [sec_id])
    if old_key:
        stats["_old_keys"].append(old_key)
    return ""


def _drop_outdated_pdf(conn: Conn, sec_id: int, old_key: str, stats: dict) -> None:
    """Stop offering a PDF with the text from before the import. Its file goes once the import is saved."""
    conn.execute("UPDATE code_sections SET object_key = '' WHERE id = %s", (sec_id,))
    mark_companion_stale_if_changed(conn, "codification", sec_id, "removed")
    stats["_old_keys"] += [old_key, *pdf_companions.forget_originals(conn, "codification", [sec_id])]


def _settle_pdf(
    conn: Conn, sec_id: int, number: str, source_ref: str, old_key: str, text_changed: bool, user: dict, stats: dict
) -> None:
    """Give an imported section its new PDF. Without one, the PDF it had stays only if the text is still the same."""
    problem = ""
    if source_ref:
        problem = _attach_source_pdf(conn, sec_id, number, source_ref, old_key, user, stats)
        if not problem:
            return
    # Only an import has a place for the files to delete; other callers replace the PDF themselves
    if old_key and "_old_keys" in stats:
        if text_changed:
            _drop_outdated_pdf(conn, sec_id, old_key, stats)
            kept = "Its earlier PDF was removed because the text changed. Downloads now use a PDF made from the new text."
            problem = f"{problem} {kept}" if problem else f"Section {number}: {kept}"
        elif problem:
            problem += " It keeps its earlier PDF because the text did not change."
    if problem:
        stats["warnings"].append(problem)


def _update_section(
    conn: Conn, chap_id: int, parent_id: int | None, section: IncomingSection, existing: Row, is_published: bool, user: dict
) -> bool:
    """Save the new values. Answers whether the text is different."""
    sec_id = existing["id"]
    validate_parent_ref(conn, chap_id, sec_id, parent_id)
    values = merged_values(section, existing)
    conn.execute(
        "UPDATE code_sections SET parent_id = %s, node_type = %s, title = %s, article = %s, body = %s, "
        "ordinance_ref = %s, effective_date = %s, source_pdf_url = %s, updated_at = now() WHERE id = %s",
        (
            parent_id, section.node_type, values["title"], values["article"], values["body"],
            values["ordinance_ref"], values["effective_date"], values["source_pdf_url"], sec_id,
        ),
    )
    if not is_published and section_publicly_visible(conn, sec_id):
        # It was hidden by the section above it; the import moved it somewhere public
        conn.execute("UPDATE code_sections SET is_published = FALSE WHERE id = %s", (sec_id,))
    if values["body"] != (existing["body"] or "") or values["title"] != existing["title"]:
        insert_revision(conn, {
            "section_id": sec_id, "ordinance_number": values["ordinance_ref"], "effective_date": values["effective_date"],
            "change_summary": f"Imported PDF ({section.source_filename})", "previous_body": existing["body"],
            "new_body": values["body"], "edited_by": user["username"],
        })
    return values["body"].split() != (existing["body"] or "").split()


def _insert_section(
    conn: Conn, chap_id: int, parent_id: int | None, number: str, section: IncomingSection, sort_order: int,
    is_published: bool, user: dict,
) -> int:
    sec_id = returned_row(conn.execute(
        "INSERT INTO code_sections (chapter_id, parent_id, node_type, section_number, article, title, summary, body, ordinance_ref, effective_date, source_pdf_url, sort_order, is_published) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (
            chap_id, parent_id, section.node_type, number, section.article, section.title, section.summary, section.body,
            section.ordinance_ref, section.effective_date, section.source_pdf_url, sort_order, is_published,
        ),
    ))[0]
    insert_revision(conn, {
        "section_id": sec_id, "ordinance_number": section.ordinance_ref, "effective_date": section.effective_date,
        "change_summary": f"Created from PDF ({section.source_filename})", "new_body": section.body, "edited_by": user["username"],
    })
    return sec_id


def _save_over(
    conn: Conn, chap_id: int, parent_id: int | None, number: str, section: IncomingSection, existing: Row,
    overwrite_existing: bool, is_published: bool, user: dict, stats: dict,
) -> tuple[IncomingSection, bool, bool]:
    """Update a section the code already has, if it may be.

    Returns what is left to import of it, whether it was updated, and whether its text is different now.
    """
    action = what_to_do(conn, existing, overwrite_existing, is_published)
    if action == "skip":
        stats["sections_skipped"] += 1
        return section, False, False
    if action == "keep_public":
        stats.setdefault("_published_kept", []).append(number)
        stats["published_skipped"] = stats.get("published_skipped", 0) + 1
        return section, False, False
    if section.text_incomplete and (existing["body"] or "").strip():
        stats["warnings"].append(
            f"Section {number}: kept the existing text because some pages of the PDF could not be read."
        )
        section = without_text(section, existing)
    text_changed = _update_section(conn, chap_id, parent_id, section, existing, is_published, user)
    stats["sections_updated" if parent_id is None else "children_updated"] += 1
    return section, True, text_changed


def upsert_section_tree(
    conn: Conn,
    chap_id: int,
    nodes: list[dict],
    parent_id: int | None,
    overwrite_existing: bool,
    user: dict,
    stats: dict,
    raw_by_key: dict,
    ch_key: str,
    is_published: bool = True,
    depth: int = 0,
    node_counter: list[int] | None = None,
) -> bool:
    """Save sections with everything under them. Answers whether any of their text is new or different."""
    if depth > _MAX_TREE_DEPTH:
        raise HTTPException(status_code=400, detail=f"Section tree exceeds maximum nesting depth of {_MAX_TREE_DEPTH}")
    if node_counter is None:
        node_counter = [0]
    next_sort = (
        conn.execute(
            "SELECT COALESCE(MAX(sort_order), 0) FROM code_sections WHERE chapter_id = %s AND parent_id IS NOT DISTINCT FROM %s",
            (chap_id, parent_id),
        ).fetchone()
        or [0]
    )[0]

    any_changed = False
    for sec in nodes:
        number = str(sec.get("section_number") or "").strip()
        if not number:
            continue
        node_counter[0] += 1
        if node_counter[0] > _MAX_TREE_NODES:
            raise HTTPException(status_code=400, detail=f"Section tree exceeds maximum of {_MAX_TREE_NODES} sections")
        section = incoming_section(sec, number, stats["warnings"])
        number, existing = find_section(conn, chap_id, number, parent_id)
        if existing is None:
            next_sort += 1
            sec_id = _insert_section(conn, chap_id, parent_id, number, section, next_sort, is_published, user)
            stats["sections_created" if parent_id is None else "children_created"] += 1
            saved = text_changed = True
        else:
            sec_id = existing["id"]
            section, saved, text_changed = _save_over(
                conn, chap_id, parent_id, number, section, existing, overwrite_existing, is_published, user, stats
            )
        if section.children:
            text_changed |= upsert_section_tree(
                conn,
                chap_id,
                section.children,
                sec_id,
                overwrite_existing,
                user,
                stats,
                raw_by_key,
                ch_key,
                is_published=is_published,
                depth=depth + 1,
                node_counter=node_counter,
            )
        if saved:
            # After the sections under it, because its PDF holds their text too
            old_key = (existing["object_key"] or "") if existing else ""
            _settle_pdf(conn, sec_id, number, section.source_ref, old_key, text_changed, user, stats)
        any_changed |= text_changed
    return any_changed


def commit_chapters_tree(
    conn: Conn,
    merged_chapters: list[dict],
    target_chap_info: dict | None,
    overwrite_existing: bool,
    publish_immediately: bool,
    user: dict,
    stats: dict,
    raw_by_key: dict,
) -> None:
    require_distinct_numbers(merged_chapters, one_chapter=target_chap_info is not None)
    existing_chaps = chapters_by_prefix(conn)
    next_chap_sort = (conn.execute("SELECT COALESCE(MAX(sort_order), 0) FROM code_chapters").fetchone() or [0])[0]

    for ch in merged_chapters:
        ch_key = str(ch.get("code_prefix") or "General").strip().lower()
        if target_chap_info is not None:
            chap_id = target_chap_info["id"]
            ch_key = target_chap_info["code_prefix"].strip().lower()
        elif ch_key in existing_chaps:
            chap_id = existing_chaps[ch_key]
        else:
            next_chap_sort += 1
            prefix, title = incoming_chapter(ch)
            crow = returned_row(conn.execute(
                "INSERT INTO code_chapters (code_prefix, title, sort_order, is_published) "
                "VALUES (%s, %s, %s, %s) RETURNING id",
                (prefix, title, next_chap_sort, publish_immediately),
            ))
            chap_id = crow[0]
            existing_chaps[ch_key] = chap_id
            stats["chapters_created"] += 1

        upsert_section_tree(
            conn,
            chap_id,
            ch.get("sections") or [],
            None,
            overwrite_existing,
            user,
            stats,
            raw_by_key,
            ch_key,
            is_published=publish_immediately,
            node_counter=stats.setdefault("_node_counter", [0]),
        )

    stats.setdefault("published_skipped", 0)
    kept = stats.get("_published_kept") or []
    if kept:
        names = ", ".join(kept[:20]) + (f" and {len(kept) - 20} more" if len(kept) > 20 else "")
        stats["warnings"].append(
            f"{counted(len(kept), 'published section was', 'published sections were')} left unchanged because \"Publish immediately\" is off: {names}. "
            "Turn it on to replace public text, or unpublish those sections first."
        )
