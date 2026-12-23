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

"""Municipal Codification module: recursive City Code tree, revisions, OCR/PDF/URL/ZIP bulk import, & reader."""
"""Municipal Codification bulk import: URL/HTML/ZIP/PDF scraping, preview, and commit."""
from contextlib import ExitStack
import hashlib
import io
import json
import logging
import os
from urllib.parse import unquote, urlparse
from typing import Any
import uuid

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from ..audit import record_audit
from ..auth.config import require_not_demo_mode
from ..auth.sessions import require_permission
from ..codification_parser import (
    clean_pdf_pages,
    count_subsections,
    extract_ordinance_metadata,
    extract_pdf_document,
    parse_code_pdf,
    split_section_body_into_children,
)
from ..db import pool
from ..rate_limit import is_rate_limiting_enabled, rate_limiter
from ..storage import document_bucket, document_storage, remove_storage_objects, staged_object
from ..tenancy import get_current_tenant_slug, tenant_object_key
from .published import section_publicly_visible
from .schema import (
    MAX_CODE_PDF_BYTES,
    MAX_ZIP_UNCOMPRESSED_BYTES,
    _SAFE_FILENAME_RE,
)
from .services import norm_node_type, require_unchanged, validate_optional_source_pdf_url, validate_parent_ref

router = APIRouter()
logger = logging.getLogger(__name__)

MAX_IMPORT_FILES = 50
MAX_IMPORT_URLS = 50
MAX_OVERRIDE_TREE_BYTES = 20 * 1024 * 1024


from .url_discovery import (
    fetch_public_pdf_bytes,
    unpack_pdf_zip,
)
from ..pdf_accessibility import companions as pdf_companions
from ..pdf_accessibility.companions import mark_companion_stale_if_changed
from ..rows import Conn, returned_row

_MAX_TREE_DEPTH = 10
_MAX_TREE_NODES = 2000


def _attach_source_pdf(
    conn: Conn,
    sec_id: int,
    sec_num: str,
    source_ref: str,
    old_key: str,
    user: dict,
    stats: dict,
) -> None:
    """Attach the uploaded PDF a section was parsed from, applying the same policy as a direct PDF upload."""

    pdf = (stats.get("_pdf_by_ref") or {}).get(source_ref)
    if pdf is None:
        stats["warnings"].append(f"Section {sec_num}: imported without its original PDF because the file was not included.")
        return
    fname, raw = pdf
    try:
        pdf_companions.enforce_pdf_upload_policy(
            conn, user, "codification", sec_id, raw, filename=fname, override_reason=stats.get("_override_reason", "")
        )
    except HTTPException as exc:
        stats["warnings"].append(f"Section {sec_num}: text imported, but {fname} was not attached. {exc.detail}")
        return
    new_key = stats["_stage_pdf"](fname, raw)
    conn.execute("UPDATE code_sections SET object_key = %s WHERE id = %s", (new_key, sec_id))
    mark_companion_stale_if_changed(conn, "codification", sec_id, source_ref)
    if old_key:
        stats["_old_keys"].append(old_key)


def upsert_section_tree(  # noqa: C901, PLR0912, PLR0915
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
) -> None:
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

    for _idx, sec in enumerate(nodes):
        sec_num = str(sec.get("section_number") or "").strip()
        if not sec_num:
            continue
        node_counter[0] += 1
        if node_counter[0] > _MAX_TREE_NODES:
            raise HTTPException(status_code=400, detail=f"Section tree exceeds maximum of {_MAX_TREE_NODES} sections")
        title = str(sec.get("title") or "").strip() or f"Section {sec_num}"
        ntype = norm_node_type(sec.get("node_type") or ("series" if sec.get("children") else "section"))
        art = str(sec.get("article") or "").strip()
        body = str(sec.get("body") or "").strip()
        ord_ref = str(sec.get("ordinance_ref") or "").strip()
        eff_date = str(sec.get("effective_date") or "").strip()
        summary = str(sec.get("summary") or "").strip()
        src_url = validate_optional_source_pdf_url(str(sec.get("source_pdf_url") or ""))
        child_nodes = sec.get("children") if isinstance(sec.get("children"), list) else []

        existing_sec = conn.execute(
            "SELECT id, parent_id, node_type, title, article, body, ordinance_ref, effective_date, object_key, source_pdf_url "
            "FROM code_sections WHERE chapter_id = %s AND LOWER(section_number) = LOWER(%s)",
            (chap_id, sec_num),
        ).fetchone()

        if existing_sec and existing_sec["id"] == parent_id:
            sec_num = f"{sec_num}-sub"
            existing_sec = conn.execute(
                "SELECT id, parent_id, node_type, title, article, body, ordinance_ref, effective_date, object_key, source_pdf_url "
                "FROM code_sections WHERE chapter_id = %s AND LOWER(section_number) = LOWER(%s)",
                (chap_id, sec_num),
            ).fetchone()

        kept_public = bool(
            existing_sec and overwrite_existing and not is_published and section_publicly_visible(conn, existing_sec["id"])
        )
        if existing_sec and not overwrite_existing:
            stats["sections_skipped"] += 1
            sec_id = existing_sec["id"]
        elif existing_sec and kept_public:
            # Importing without publishing must not change what the public already reads
            stats.setdefault("_published_kept", []).append(sec_num)
            stats["published_skipped"] = stats.get("published_skipped", 0) + 1
            sec_id = existing_sec["id"]
        elif existing_sec:
            sec_id = existing_sec["id"]
            if sec.get("text_incomplete") and (existing_sec["body"] or "").strip():
                stats["warnings"].append(
                    f"Section {sec_num}: kept the existing text because some pages of the PDF could not be read."
                )
                body, child_nodes, ntype = "", [], existing_sec["node_type"]
            validate_parent_ref(conn, chap_id, sec_id, parent_id)
            next_title = existing_sec["title"] if (existing_sec["title"] and title.startswith("Section ")) else (title or existing_sec["title"])
            next_art = art or existing_sec["article"] or ""
            next_body = body if (child_nodes or body) else (existing_sec["body"] or "")
            next_ord = ord_ref or existing_sec["ordinance_ref"] or ""
            next_eff = eff_date or existing_sec["effective_date"] or ""
            next_src = src_url or existing_sec["source_pdf_url"] or ""
            conn.execute(
                "UPDATE code_sections SET parent_id = %s, node_type = %s, title = %s, article = %s, body = %s, "
                "ordinance_ref = %s, effective_date = %s, source_pdf_url = %s, updated_at = now() WHERE id = %s",
                (parent_id, ntype, next_title, next_art, next_body, next_ord, next_eff, next_src, sec_id),
            )
            if not is_published and section_publicly_visible(conn, sec_id):
                # It was hidden by the section above it; the import moved it somewhere public
                conn.execute("UPDATE code_sections SET is_published = FALSE WHERE id = %s", (sec_id,))
            if next_body != (existing_sec["body"] or "") or next_title != existing_sec["title"]:
                conn.execute(
                    "INSERT INTO code_revisions (section_id, ordinance_number, effective_date, change_summary, previous_body, new_body, edited_by) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                    (sec_id, next_ord, next_eff, f"Imported PDF ({sec.get('source_filename', 'upload.pdf')})", existing_sec["body"], next_body, user["username"]),
                )
            if parent_id is None:
                stats["sections_updated"] += 1
            else:
                stats["children_updated"] += 1
        else:
            next_sort += 1
            srow = returned_row(conn.execute(
                "INSERT INTO code_sections (chapter_id, parent_id, node_type, section_number, article, title, summary, body, ordinance_ref, effective_date, source_pdf_url, sort_order, is_published) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
                (chap_id, parent_id, ntype, sec_num, art, title, summary, body, ord_ref, eff_date, src_url, next_sort, is_published),
            ))
            sec_id = srow[0]
            conn.execute(
                "INSERT INTO code_revisions (section_id, ordinance_number, effective_date, change_summary, new_body, edited_by) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (sec_id, ord_ref, eff_date, f"Created from PDF ({sec.get('source_filename', 'upload.pdf')})", body, user["username"]),
            )
            if parent_id is None:
                stats["sections_created"] += 1
            else:
                stats["children_created"] += 1

        source_ref = str(sec.get("source_ref") or "")
        if source_ref and not kept_public and (overwrite_existing or not existing_sec):
            _attach_source_pdf(conn, sec_id, sec_num, source_ref, existing_sec["object_key"] if existing_sec else "", user, stats)

        if child_nodes:
            upsert_section_tree(
                conn,
                chap_id,
                child_nodes,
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


def _append_parsed_to_chapters(
    parsed: dict,
    source_label: str,
    merged_chapters: list[dict],
    chap_by_key: dict[str, dict],
    target_chap_info: dict | None,
    pdf_by_ref: dict[str, tuple[str, bytes]] | None = None,
    raw_bytes: bytes | None = None,
    safe_fname: str = "",
    source_pdf_url: str = "",
    fallback_title: str = "",
) -> None:
    is_single = parsed.get("kind") == "section"
    source_ref = ""
    if is_single and pdf_by_ref is not None and raw_bytes is not None:
        # A content hash still identifies the file after a section is renumbered in the preview
        source_ref = hashlib.sha256(raw_bytes).hexdigest()
        pdf_by_ref[source_ref] = (safe_fname or "section.pdf", raw_bytes)
    for ch in parsed.get("chapters", []):
        ch_prefix = target_chap_info["code_prefix"] if target_chap_info else ch["code_prefix"]
        ch_title = target_chap_info["title"] if target_chap_info else ch["title"]
        ch_key = ch_prefix.lower()
        bucket_chap = chap_by_key.get(ch_key)
        if not bucket_chap:
            bucket_chap = {"code_prefix": ch_prefix, "title": ch_title, "sections": []}
            chap_by_key[ch_key] = bucket_chap
            merged_chapters.append(bucket_chap)
        for sec in ch.get("sections", []):
            sec_title = sec.get("title") or ""
            if fallback_title and (not sec_title or sec_title.startswith(("Section ", "Untitled"))):
                sec_title = fallback_title
            sec_copy = {**sec, "title": sec_title, "source_filename": source_label}
            if source_pdf_url:
                sec_copy["source_pdf_url"] = source_pdf_url
            if source_ref:
                sec_copy["source_ref"] = source_ref
            if is_single and parsed.get("unread_pages"):
                sec_copy["text_incomplete"] = True
            bucket_chap["sections"].append(sec_copy)


def _commit_chapters_tree(
    conn: Conn,
    merged_chapters: list[dict],
    target_chap_info: dict | None,
    overwrite_existing: bool,
    publish_immediately: bool,
    user: dict,
    stats: dict,
    raw_by_key: dict,
) -> None:
    existing_chaps = {
        r["code_prefix"].strip().lower(): (r["id"], r["code_prefix"], r["title"])
        for r in conn.execute("SELECT id, code_prefix, title FROM code_chapters").fetchall()
    }
    next_chap_sort = (conn.execute("SELECT COALESCE(MAX(sort_order), 0) FROM code_chapters").fetchone() or [0])[0]

    for ch in merged_chapters:
        ch_key = str(ch.get("code_prefix") or "General").strip().lower()
        if target_chap_info is not None:
            chap_id = target_chap_info["id"]
            ch_key = target_chap_info["code_prefix"].strip().lower()
        elif ch_key in existing_chaps:
            chap_id = existing_chaps[ch_key][0]
        else:
            next_chap_sort += 1
            crow = returned_row(conn.execute(
                "INSERT INTO code_chapters (code_prefix, title, sort_order, is_published) "
                "VALUES (%s, %s, %s, %s) RETURNING id",
                (ch.get("code_prefix") or "General", ch.get("title") or "City Code", next_chap_sort, publish_immediately),
            ))
            chap_id = crow[0]
            existing_chaps[ch_key] = (chap_id, ch.get("code_prefix"), ch.get("title"))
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
            f"{len(kept)} published section(s) were left unchanged because \"Publish immediately\" is off: {names}. "
            "Turn it on to replace public text, or unpublish those sections first."
        )


@router.post("/sections/{section_id}/pdf")
async def upload_section_pdf(  # noqa: C901, PLR0915
    section_id: int,
    file: UploadFile = File(...),
    auto_extract: bool = Form(True),
    replace_text: bool = Form(False),
    split_children: bool = Form(True),
    enable_ocr: bool = Form(True),
    override_reason: str = Form("", max_length=500),
    expected_updated_at: str = Form("", max_length=64),
    user: dict = Depends(require_permission("codification.manage")),
):
    """Attach a PDF to a section. Its text fills an empty section; existing text is replaced only with ``replace_text``."""
    require_not_demo_mode("Uploading code section PDFs")
    raw = await file.read(MAX_CODE_PDF_BYTES + 1)
    if len(raw) > MAX_CODE_PDF_BYTES:
        raise HTTPException(status_code=413, detail="PDF exceeds 50 MB limit")
    if not raw.startswith(b"%PDF-"):
        raise HTTPException(status_code=400, detail="Uploaded file must be a valid PDF")

    orig_name = _SAFE_FILENAME_RE.sub("_", (file.filename or "section.pdf").strip()) or "section.pdf"

    def _upload_and_commit() -> dict:  # noqa: C901, PLR0915

        with pool.connection() as pre_conn:
            current = pre_conn.execute("SELECT body, updated_at FROM code_sections WHERE id = %s", (section_id,)).fetchone()
            if not current:
                raise HTTPException(status_code=404, detail="Section not found")
            require_unchanged(current["updated_at"], expected_updated_at)
            pdf_companions.enforce_pdf_upload_policy(
                pre_conn,
                user,
                "codification",
                section_id,
                raw,
                filename=orig_name,
                override_reason=override_reason,
            )

        obj_key = tenant_object_key(f"codification/{section_id}/{uuid.uuid4().hex[:12]}_{orig_name}")
        old_key = ""
        with staged_object(document_storage(), document_bucket(), obj_key, io.BytesIO(raw), length=len(raw), content_type="application/pdf"):
            parsed_body = ""
            parsed_ord = ""
            parsed_eff = ""
            parsed_art = ""
            parsed_children: list[dict] = []
            used_ocr = False
            ocr_pages: list[int] = []
            pages = 0
            unread_pages: list[int] = []
            warnings: list[str] = []

            if auto_extract and (replace_text or not (current["body"] or "").strip()):
                try:
                    parsed = parse_code_pdf(raw, orig_name, split_children, enable_ocr)
                    pages = int(parsed.get("pages") or 0)
                    used_ocr = bool(parsed.get("used_ocr"))
                    ocr_pages = list(parsed.get("ocr_pages") or [])
                    unread_pages = list(parsed.get("unread_pages") or [])
                    warnings = list(parsed.get("warnings") or [])
                    all_secs = [s for ch in parsed.get("chapters", []) for s in ch.get("sections", [])]
                    if len(all_secs) == 1:
                        parsed_body = (all_secs[0].get("body") or "").strip()
                        parsed_ord = all_secs[0].get("ordinance_ref") or ""
                        parsed_eff = all_secs[0].get("effective_date") or ""
                        parsed_art = all_secs[0].get("article") or ""
                        parsed_children = list(all_secs[0].get("children") or [])
                    else:
                        parsed_body = clean_pdf_pages(parsed.get("pages_text") or [])
                        meta = extract_ordinance_metadata(parsed_body, orig_name)
                        parsed_ord = meta["ordinance_ref"]
                        parsed_eff = meta["effective_date"]
                except Exception:
                    logger.warning("Could not extract text from PDF uploaded to section %s", section_id, exc_info=True)
                    parsed_body = ""
                    parsed_children = []
                    warnings = ["The PDF was attached, but its text could not be extracted."]

            children_created = 0
            with pool.connection() as conn:
                old = conn.execute(
                    "SELECT chapter_id, object_key, body, ordinance_ref, effective_date, article, node_type, updated_at "
                    "FROM code_sections WHERE id = %s FOR UPDATE",
                    (section_id,),
                ).fetchone()
                if not old:
                    raise HTTPException(status_code=404, detail="Section not found")
                require_unchanged(old["updated_at"], expected_updated_at)
                chap_id = old["chapter_id"]
                old_key = old["object_key"] or ""
                final_body = old["body"] or ""
                text_kept = False
                if final_body.strip() and (parsed_body or parsed_children) and (unread_pages or not replace_text):
                    text_kept = True
                    parsed_body, parsed_children = "", []
                    if unread_pages:
                        warnings.append("The existing section text was kept because the PDF could not be read in full.")
                if parsed_body or parsed_children:
                    next_ord = old["ordinance_ref"] or parsed_ord
                    next_eff = old["effective_date"] or parsed_eff
                    next_art = old["article"] or parsed_art
                    next_ntype = "series" if parsed_children else (old["node_type"] or "section")
                    final_body = parsed_body
                    conn.execute(
                        "UPDATE code_sections SET object_key = %s, node_type = %s, body = %s, ordinance_ref = %s, effective_date = %s, article = %s, updated_at = now() WHERE id = %s",
                        (obj_key, next_ntype, parsed_body, next_ord, next_eff, next_art, section_id),
                    )
                    conn.execute(
                        "INSERT INTO code_revisions (section_id, ordinance_number, effective_date, change_summary, previous_body, new_body, edited_by) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                        (section_id, next_ord, next_eff, f"Uploaded & auto-extracted PDF: {orig_name}", old["body"], parsed_body, user["username"]),
                    )
                    if parsed_children:
                        stats: dict[str, Any] = {"sections_created": 0, "sections_updated": 0, "sections_skipped": 0, "children_created": 0, "children_updated": 0, "warnings": []}
                        upsert_section_tree(conn, chap_id, parsed_children, section_id, True, user, stats, {}, "")
                        children_created = stats["children_created"]
                        warnings.extend(stats["warnings"])
                else:
                    next_ord = old["ordinance_ref"]
                    next_eff = old["effective_date"]
                    conn.execute("UPDATE code_sections SET object_key = %s, updated_at = now() WHERE id = %s", (obj_key, section_id))
                    conn.execute(
                        "INSERT INTO code_revisions (section_id, change_summary, edited_by) VALUES (%s, %s, %s)",
                        (section_id, f"Uploaded PDF: {orig_name}", user["username"]),
                    )
                record_audit(
                    user["username"],
                    "codification.section_pdf_uploaded",
                    "code_sections",
                    section_id,
                    f"Uploaded PDF '{orig_name}' (extracted={bool(parsed_body or parsed_children)}, children={children_created})",
                    conn=conn,
                )
                mark_companion_stale_if_changed(conn, "codification", section_id, hashlib.sha256(raw).hexdigest())
                updated_at = returned_row(conn.execute(
                    "SELECT updated_at FROM code_sections WHERE id = %s", (section_id,)
                ))[0].isoformat()
        if old_key and old_key != obj_key:
            remove_storage_objects([old_key])
        return {
            "ok": True,
            "has_uploaded_pdf": True,
            "extracted": bool(parsed_body or parsed_children),
            "pages": pages,
            "used_ocr": used_ocr,
            "ocr_pages": ocr_pages,
            "unread_pages": unread_pages,
            "warnings": warnings,
            "text_kept": text_kept,
            "children_created": children_created,
            "body": final_body,
            "updated_at": updated_at,
            "ordinance_ref": next_ord,
            "effective_date": next_eff,
        }

    return await run_in_threadpool(_upload_and_commit)


@router.get("/sections/{section_id}/revisions")
def list_section_revisions(section_id: int, _: dict = Depends(require_permission("codification.manage"))):
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT id, ordinance_number, effective_date, change_summary, previous_body, new_body, edited_by, created_at "
            "FROM code_revisions WHERE section_id = %s ORDER BY id DESC",
            (section_id,),
        ).fetchall()
    return [
        {
            "id": r["id"], "ordinance_number": r["ordinance_number"], "effective_date": r["effective_date"],
            "change_summary": r["change_summary"], "previous_body": r["previous_body"], "new_body": r["new_body"],
            "edited_by": r["edited_by"], "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        }
        for r in rows
    ]


@router.post("/sections/{section_id}/extract-pdf")
async def extract_section_pdf_text(
    section_id: int,
    raw: bool = False,
    enable_ocr: bool = True,
    _: dict = Depends(require_permission("codification.manage")),
):
    # audit-exempt: read-only PDF text extraction
    require_not_demo_mode("Extracting section PDF text")
    def _run_extract() -> dict:
        with pool.connection() as conn:
            row = conn.execute(
                "SELECT object_key, source_pdf_url FROM code_sections WHERE id = %s", (section_id,)
            ).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Section not found")
        obj_key, src_url = row["object_key"], (row["source_pdf_url"] or "").strip()
        pdf_bytes: bytes | None = None
        if obj_key:
            obj = document_storage().get_object(document_bucket(), obj_key)
            try:
                pdf_bytes = obj.read(MAX_CODE_PDF_BYTES + 1)
            finally:
                obj.close()
                obj.release_conn()
            if len(pdf_bytes) > MAX_CODE_PDF_BYTES:
                raise ValueError("Stored PDF exceeds size limit")
        elif src_url.startswith(("https://", "http://")):
            pdf_bytes = fetch_public_pdf_bytes(src_url)
        else:
            raise ValueError("No uploaded PDF or source PDF URL on this section")

        doc_info = extract_pdf_document(pdf_bytes, enable_ocr=enable_ocr)
        pages_text = doc_info["pages_text"]
        combined = "\n\n".join(t for t in pages_text if t) if raw else clean_pdf_pages(pages_text)
        meta = extract_ordinance_metadata(combined, src_url)
        return {
            "text": combined,
            "pages": doc_info["page_count"],
            "used_ocr": doc_info["used_ocr"],
            "ocr_pages": doc_info["ocr_pages"],
            "unread_pages": doc_info.get("unread_pages") or [],
            "warnings": doc_info.get("warnings") or [],
            "ordinance_ref": meta["ordinance_ref"],
            "effective_date": meta["effective_date"],
            "subsection_count": count_subsections(combined),
        }

    try:
        return await run_in_threadpool(_run_extract)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logging.getLogger(__name__).warning("Could not extract PDF text for section %s", section_id, exc_info=True)
        raise HTTPException(status_code=400, detail="Could not extract PDF text") from exc


def _limit_text_parsing(user: dict) -> None:
    """Hold each account to 30 reformat or split runs a minute; every run parses the whole section."""
    if not is_rate_limiting_enabled():
        return
    key = f"{get_current_tenant_slug() or 'default'}:{user['username']}"
    allowed, _, retry_after = rate_limiter.check("codification_text_parsing", key, 30, 60)
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail="Too many reformat or split requests. Please wait a moment and try again.",
            headers={"Retry-After": str(retry_after)},
        )


class SectionBodyIn(BaseModel):
    body: str | None = Field(default=None, max_length=500000)
    expected_updated_at: str | None = Field(default=None, max_length=64)


@router.post("/sections/{section_id}/reformat")
def reformat_section_body(
    section_id: int,
    apply: bool = False,
    payload: SectionBodyIn | None = Body(default=None),
    user: dict = Depends(require_permission("codification.manage")),
):
    require_not_demo_mode("Reformatting code sections")
    _limit_text_parsing(user)
    with pool.connection() as conn:
        q = (
            "SELECT body, ordinance_ref, effective_date, updated_at FROM code_sections WHERE id = %s FOR UPDATE"
            if apply
            else "SELECT body, ordinance_ref, effective_date, updated_at FROM code_sections WHERE id = %s"
        )
        row = conn.execute(q, (section_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Section not found")
        cur_body, cur_ord, cur_eff = row["body"] or "", row["ordinance_ref"] or "", row["effective_date"] or ""
        updated_at = row["updated_at"]
        if apply and payload is not None:
            require_unchanged(updated_at, payload.expected_updated_at)
        source_body = payload.body if (payload is not None and payload.body is not None) else cur_body
        cleaned = clean_pdf_pages([source_body])
        meta = extract_ordinance_metadata(cleaned)
        next_ord = cur_ord or meta["ordinance_ref"]
        next_eff = cur_eff or meta["effective_date"]
        if apply and (cleaned != cur_body or next_ord != cur_ord or next_eff != cur_eff):
            updated_at = returned_row(conn.execute(
                "UPDATE code_sections SET body = %s, ordinance_ref = %s, effective_date = %s, updated_at = now() WHERE id = %s RETURNING updated_at",
                (cleaned, next_ord, next_eff, section_id),
            ))[0]
            conn.execute(
                "INSERT INTO code_revisions (section_id, ordinance_number, effective_date, change_summary, previous_body, new_body, edited_by) "
                "VALUES (%s, %s, %s, 'Reformatted code text', %s, %s, %s)",
                (section_id, next_ord, next_eff, cur_body, cleaned, user["username"]),
            )
            record_audit(
                user["username"],
                "codification.section_reformatted",
                "code_sections",
                section_id,
                f"Reformatted section #{section_id}",
                conn=conn,
            )
    return {
        "id": section_id,
        "body": cleaned,
        "ordinance_ref": next_ord,
        "effective_date": next_eff,
        "subsection_count": count_subsections(cleaned),
        "updated_at": updated_at.isoformat(),
        "applied": apply,
    }


@router.post("/sections/{section_id}/split")
def split_section_into_children_endpoint(
    section_id: int,
    apply: bool = False,
    payload: SectionBodyIn | None = Body(default=None),
    user: dict = Depends(require_permission("codification.manage")),
):
    require_not_demo_mode("Splitting code sections")
    _limit_text_parsing(user)
    with pool.connection() as conn:
        q = (
            "SELECT chapter_id, section_number, body, ordinance_ref, effective_date, updated_at FROM code_sections WHERE id = %s FOR UPDATE"
            if apply
            else "SELECT chapter_id, section_number, body, ordinance_ref, effective_date, updated_at FROM code_sections WHERE id = %s"
        )
        row = conn.execute(q, (section_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Section not found")
        chap_id, sec_num, cur_body, cur_ord, cur_eff = row["chapter_id"], row["section_number"], row["body"] or "", row["ordinance_ref"] or "", row["effective_date"] or ""
        updated_at = row["updated_at"]
        if apply and payload is not None:
            require_unchanged(updated_at, payload.expected_updated_at)
        source_body = payload.body if (payload is not None and payload.body is not None) else cur_body
        cleaned = clean_pdf_pages([source_body])
        preamble, children, scheme = split_section_body_into_children(cleaned, parent_number=sec_num)

        created = 0
        updated = 0
        meta = extract_ordinance_metadata(cleaned)
        next_ord = cur_ord or meta["ordinance_ref"]
        next_eff = cur_eff or meta["effective_date"]
        if apply and len(children) >= 2:
            updated_at = returned_row(conn.execute(
                "UPDATE code_sections SET node_type = 'series', body = %s, ordinance_ref = %s, effective_date = %s, updated_at = now() WHERE id = %s RETURNING updated_at",
                (preamble, next_ord, next_eff, section_id),
            ))[0]
            conn.execute(
                "INSERT INTO code_revisions (section_id, ordinance_number, effective_date, change_summary, previous_body, new_body, edited_by) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (section_id, next_ord, next_eff, f"Split into {len(children)} child sections ({scheme})", cur_body, preamble, user["username"]),
            )
            stats: dict[str, Any] = {"sections_created": 0, "sections_updated": 0, "sections_skipped": 0, "children_created": 0, "children_updated": 0, "warnings": []}
            upsert_section_tree(conn, chap_id, children, section_id, True, user, stats, {}, "")
            created = stats["children_created"]
            updated = stats["children_updated"]
            record_audit(
                user["username"],
                "codification.section_split",
                "code_sections",
                section_id,
                f"Split section {sec_num} into {len(children)} child section(s) (created={created}, updated={updated})",
                conn=conn,
            )

    return {
        "id": section_id,
        "scheme": scheme,
        "preamble": preamble,
        "ordinance_ref": next_ord,
        "effective_date": next_eff,
        "children_count": len(children),
        "children": [
            {"section_number": c["section_number"], "title": c["title"], "body_length": len(c.get("body") or "")}
            for c in children
        ],
        "children_created": created,
        "children_updated": updated,
        "updated_at": updated_at.isoformat(),
        "applied": bool(apply and len(children) >= 2),
    }


def _preview_nodes(nodes: list[dict]) -> tuple[list[dict], int]:
    out = []
    count = 0
    for s in nodes:
        kids, k_cnt = _preview_nodes(s.get("children") or [])
        count += 1 + k_cnt
        item = {
            "section_number": s.get("section_number", ""),
            "node_type": s.get("node_type", "section"),
            "article": s.get("article", ""),
            "title": s.get("title", ""),
            "summary": s.get("summary", ""),
            "body": s.get("body", ""),
            "ordinance_ref": s.get("ordinance_ref", ""),
            "effective_date": s.get("effective_date", ""),
            "subsection_count": s.get("subsection_count", 0),
            "body_length": len(s.get("body") or ""),
            "body_preview": (s.get("body") or "")[:360],
            "source_filename": s.get("source_filename", ""),
            "children": kids,
        }
        for key in ("source_pdf_url", "source_ref"):
            if s.get(key):
                item[key] = s[key]
        out.append(item)
    return (out, count)


def _public_stats(stats: dict) -> dict:
    return {k: v for k, v in stats.items() if not k.startswith("_")}


def _build_preview_payload(
    merged_chapters: list[dict],
    files_processed: int,
    ocr_files: int,
    ocr_pages_total: int,
    warnings: list[str],
    failed: list[dict] | None = None,
) -> dict:
    preview_chapters = []
    total_nodes = 0
    for ch in merged_chapters:
        p_secs, n_cnt = _preview_nodes(ch.get("sections") or [])
        total_nodes += n_cnt
        preview_chapters.append({
            "code_prefix": ch["code_prefix"],
            "title": ch["title"],
            "sections": p_secs,
        })
    payload = {
        "mode": "preview",
        "files_processed": files_processed,
        "total_sections": len([s for ch in preview_chapters for s in ch["sections"]]),
        "total_nodes": total_nodes,
        "ocr_files": ocr_files,
        "ocr_pages": ocr_pages_total,
        "chapters": preview_chapters,
        "warnings": warnings,
    }
    if failed is not None:
        payload["failed"] = failed
    return payload


def _resolve_target_chapter(target_chapter_id: int | None) -> dict | None:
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


@router.post("/import-pdfs")
async def import_code_pdfs(  # noqa: C901, PLR0915
    files: list[UploadFile] = File(...),
    commit: bool = Form(False),
    target_chapter_id: int | None = Form(None),
    overwrite_existing: bool = Form(True),
    split_children: bool = Form(True),
    enable_ocr: bool = Form(True),
    publish_immediately: bool = Form(True),
    override_tree_json: str | None = Form(None, max_length=2 * 1024 * 1024),
    override_tree: UploadFile | None = File(None),
    override_reason: str = Form("", max_length=500),
    user: dict = Depends(require_permission("codification.manage")),
):
    """Preview or commit uploaded PDFs. A reviewed tree goes in ``override_tree`` (a JSON file part, so it
    is not held to the 1 MB form-field limit) or, when small, in ``override_tree_json``."""
    require_not_demo_mode("Bulk PDF code import")
    if not files:
        raise HTTPException(status_code=400, detail="Please upload at least one PDF or .zip file")
    if len(files) > MAX_IMPORT_FILES:
        raise HTTPException(status_code=400, detail=f"Cannot import more than {MAX_IMPORT_FILES} files per request")

    uploaded_inputs: list[tuple[str, str, bytes]] = []
    cumulative_raw_bytes = 0
    for up in files:
        orig_label = (up.filename or "upload.pdf").strip() or "upload.pdf"
        safe_fname = _SAFE_FILENAME_RE.sub("_", orig_label) or "upload.pdf"
        raw = await up.read(MAX_ZIP_UNCOMPRESSED_BYTES + 1 if orig_label.lower().endswith(".zip") else MAX_CODE_PDF_BYTES + 1)
        cumulative_raw_bytes += len(raw)
        if cumulative_raw_bytes > MAX_ZIP_UNCOMPRESSED_BYTES:
            raise HTTPException(status_code=413, detail="Uploaded files exceed maximum cumulative import size limit")
        uploaded_inputs.append((orig_label, safe_fname, raw))

    tree_json: str | bytes | None = override_tree_json
    if override_tree is not None:
        tree_json = await override_tree.read(MAX_OVERRIDE_TREE_BYTES + 1)
    if tree_json and len(tree_json) > MAX_OVERRIDE_TREE_BYTES:
        raise HTTPException(status_code=413, detail="The reviewed import tree exceeds the maximum size")

    def _process_import() -> dict:  # noqa: C901, PLR0912, PLR0915
        merged_chapters: list[dict] = []
        chap_by_key: dict[str, dict] = {}
        warnings: list[str] = []
        failed: list[dict] = []
        files_processed = 0
        ocr_files = 0
        ocr_pages_total = 0
        pdf_by_ref: dict[str, tuple[str, bytes]] = {}
        target_chap_info = _resolve_target_chapter(target_chapter_id)

        pdf_entries: list[tuple[str, str, bytes]] = []
        total_pdf_bytes = 0
        for orig_label, safe_fname, raw in uploaded_inputs:
            if orig_label.lower().endswith(".zip") or raw[:4] == b"PK\x03\x04":
                for inner_name, inner_bytes in unpack_pdf_zip(raw, orig_label, warnings):
                    if len(pdf_entries) >= MAX_IMPORT_FILES:
                        warnings.append(f"{inner_name}: skipped (exceeds {MAX_IMPORT_FILES}-file import limit)")
                        break
                    if total_pdf_bytes + len(inner_bytes) > MAX_ZIP_UNCOMPRESSED_BYTES:
                        warnings.append(f"{inner_name}: skipped (exceeds cumulative import size limit)")
                        break
                    total_pdf_bytes += len(inner_bytes)
                    safe_inner = _SAFE_FILENAME_RE.sub("_", inner_name) or "section.pdf"
                    pdf_entries.append((inner_name, safe_inner, inner_bytes))
                continue
            if len(raw) > MAX_CODE_PDF_BYTES:
                warnings.append(f"{orig_label}: skipped (exceeds 50 MB limit)")
                continue
            if not raw.startswith(b"%PDF-"):
                warnings.append(f"{orig_label}: skipped (not a valid PDF)")
                continue
            if len(pdf_entries) >= MAX_IMPORT_FILES:
                warnings.append(f"{orig_label}: skipped (exceeds {MAX_IMPORT_FILES}-file import limit)")
                continue
            if total_pdf_bytes + len(raw) > MAX_ZIP_UNCOMPRESSED_BYTES:
                warnings.append(f"{orig_label}: skipped (exceeds cumulative import size limit)")
                continue
            total_pdf_bytes += len(raw)
            pdf_entries.append((orig_label, safe_fname, raw))

        if commit and tree_json:
            # The admin already reviewed this tree, so the files only supply the PDFs to attach
            try:
                custom_chapters = json.loads(tree_json)
                if not isinstance(custom_chapters, list):
                    raise ValueError("override tree must be a JSON array")
                merged_chapters = [ch for ch in custom_chapters if isinstance(ch, dict) and isinstance(ch.get("sections"), list)]
            except Exception as exc:
                logger.warning("Invalid override tree payload during bulk PDF import", exc_info=True)
                raise HTTPException(status_code=400, detail="Invalid override_tree_json") from exc
            files_processed = len(pdf_entries)
            pdf_by_ref = {hashlib.sha256(raw).hexdigest(): (safe_fname, raw) for _, safe_fname, raw in pdf_entries}
        else:
            for orig_label, safe_fname, raw in pdf_entries:
                try:
                    parsed = parse_code_pdf(raw, orig_label, split_children, enable_ocr)
                except ValueError as exc:
                    failed.append({"filename": orig_label, "error": str(exc)})
                    continue
                except Exception:
                    logger.warning("Failed parsing codification PDF %s", orig_label, exc_info=True)
                    failed.append({"filename": orig_label, "error": "Could not read this PDF. The file may be damaged."})
                    continue
                files_processed += 1
                if parsed.get("used_ocr"):
                    ocr_files += 1
                    ocr_pages_total += len(parsed.get("ocr_pages") or [])
                warnings.extend(parsed.get("warnings") or [])
                _append_parsed_to_chapters(
                    parsed,
                    orig_label,
                    merged_chapters,
                    chap_by_key,
                    target_chap_info,
                    pdf_by_ref=pdf_by_ref,
                    raw_bytes=raw,
                    safe_fname=safe_fname,
                )

        if not commit:
            return _build_preview_payload(merged_chapters, files_processed, ocr_files, ocr_pages_total, warnings, failed=failed)

        stats: dict = {
            "chapters_created": 0,
            "sections_created": 0,
            "sections_updated": 0,
            "sections_skipped": 0,
            "children_created": 0,
            "children_updated": 0,
            "warnings": warnings,
        }
        old_keys_to_remove: list[str] = []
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
                "_old_keys": old_keys_to_remove,
                "_override_reason": override_reason,
            })
            with pool.connection() as conn:
                _commit_chapters_tree(
                    conn, merged_chapters, target_chap_info, overwrite_existing, publish_immediately, user, stats, {}
                )
                record_audit(
                    user["username"],
                    "codification.import_pdfs",
                    "code_chapters",
                    target_chapter_id if target_chapter_id is not None else "all",
                    f"Imported {files_processed} PDF(s): created={stats['sections_created']}, updated={stats['sections_updated']}",
                    conn=conn,
                )

        if old_keys_to_remove:
            remove_storage_objects(old_keys_to_remove)

        return {
            "mode": "committed",
            "files_processed": files_processed,
            "ocr_files": ocr_files,
            "ocr_pages": ocr_pages_total,
            "failed": failed,
            **_public_stats(stats),
        }

    return await run_in_threadpool(_process_import)


class ImportTreeIn(BaseModel):
    chapters: list[dict] = Field(..., max_length=200)
    target_chapter_id: int | None = None
    overwrite_existing: bool = True
    publish_immediately: bool = True


@router.post("/import-tree")
def import_code_tree(
    body: ImportTreeIn,
    user: dict = Depends(require_permission("codification.manage")),
):
    require_not_demo_mode("Importing code tree")
    if not body.chapters:
        raise HTTPException(status_code=400, detail="No chapters supplied for import")
    target_chap_info = _resolve_target_chapter(body.target_chapter_id)
    cleaned_chaps = [ch for ch in body.chapters if isinstance(ch, dict) and isinstance(ch.get("sections"), list)]
    stats = {
        "chapters_created": 0,
        "sections_created": 0,
        "sections_updated": 0,
        "sections_skipped": 0,
        "children_created": 0,
        "children_updated": 0,
        "warnings": [],
    }
    with pool.connection() as conn:
        _commit_chapters_tree(
            conn, cleaned_chaps, target_chap_info, body.overwrite_existing, body.publish_immediately, user, stats, {}
        )
        record_audit(
            user["username"],
            "codification.import_tree",
            "code_chapters",
            body.target_chapter_id if body.target_chapter_id is not None else "all",
            f"Imported code tree: created={stats['sections_created']}, updated={stats['sections_updated']}",
            conn=conn,
        )
    return {"mode": "committed", **_public_stats(stats)}




class ImportUrlItem(BaseModel):
    url: str = Field(..., max_length=2048)
    title: str = Field(default="", max_length=300)
    link_text: str = Field(default="", max_length=300)


class ImportUrlsIn(BaseModel):
    items: list[ImportUrlItem] = Field(..., max_length=200)
    commit: bool = False
    target_chapter_id: int | None = None
    overwrite_existing: bool = True
    split_children: bool = True
    enable_ocr: bool = True
    publish_immediately: bool = True


def _import_urls_worker(body: ImportUrlsIn, user: dict) -> dict:
    target_chap_info = _resolve_target_chapter(body.target_chapter_id)
    merged_chapters: list[dict] = []
    chap_by_key: dict[str, dict] = {}
    warnings: list[str] = []
    failed: list[dict] = []
    files_processed = 0
    ocr_files = 0
    ocr_pages_total = 0

    for item in body.items:
        url = (item.url or "").strip()
        if not url:
            continue
        parsed_u = urlparse(url)
        fname = unquote(os.path.basename(parsed_u.path)) or "document.pdf"
        try:
            raw = fetch_public_pdf_bytes(url)
            parsed = parse_code_pdf(raw, fname, split_children=body.split_children, enable_ocr=body.enable_ocr)
            files_processed += 1
            if parsed.get("used_ocr"):
                ocr_files += 1
                ocr_pages_total += len(parsed.get("ocr_pages") or [])
            warnings.extend(parsed.get("warnings") or [])
            fallback_title = (item.title or item.link_text or "").strip()
            _append_parsed_to_chapters(
                parsed,
                fname,
                merged_chapters,
                chap_by_key,
                target_chap_info,
                source_pdf_url=url,
                fallback_title=fallback_title,
            )
        except ValueError as exc:
            failed.append({"url": url, "filename": fname, "error": str(exc)})
        except Exception:
            logger.warning("Failed importing codification PDF URL %s", url, exc_info=True)
            failed.append({"url": url, "filename": fname, "error": "Failed to fetch or parse PDF"})

    if not body.commit:
        return _build_preview_payload(merged_chapters, files_processed, ocr_files, ocr_pages_total, warnings, failed=failed)

    stats = {
        "chapters_created": 0,
        "sections_created": 0,
        "sections_updated": 0,
        "sections_skipped": 0,
        "children_created": 0,
        "children_updated": 0,
        "warnings": warnings,
    }
    with pool.connection() as conn:
        _commit_chapters_tree(
            conn, merged_chapters, target_chap_info, body.overwrite_existing, body.publish_immediately, user, stats, {}
        )
        record_audit(
            user["username"],
            "codification.import_urls",
            "code_chapters",
            body.target_chapter_id if body.target_chapter_id is not None else "all",
            f"Imported {files_processed} URL PDF(s): created={stats['sections_created']}, updated={stats['sections_updated']}",
            conn=conn,
        )
    return {
        "mode": "committed",
        "files_processed": files_processed,
        "ocr_files": ocr_files,
        "ocr_pages": ocr_pages_total,
        "failed": failed,
        **_public_stats(stats),
    }


@router.post("/import-urls")
async def import_code_urls(
    body: ImportUrlsIn,
    user: dict = Depends(require_permission("codification.manage")),
):
    # audit-exempt: _import_urls_worker calls record_audit()
    require_not_demo_mode("External URL import")
    if not body.items:
        raise HTTPException(status_code=400, detail="Select at least one PDF URL")
    if len(body.items) > MAX_IMPORT_URLS:
        raise HTTPException(status_code=400, detail=f"Cannot import more than {MAX_IMPORT_URLS} URLs per request")
    return await run_in_threadpool(_import_urls_worker, body, user)
