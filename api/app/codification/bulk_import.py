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
import uuid

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from ..agendas import _bucket, _remove_storage_objects, _storage
from ..audit import record_audit
from ..auth import require_not_demo_mode, require_permission
from ..codification_parser import (
    clean_pdf_pages,
    count_subsections,
    extract_ordinance_metadata,
    extract_pdf_document,
    parse_code_pdf,
    split_section_body_into_children,
)
from ..db import pool
from ..storage import staged_object
from ..tenancy import tenant_object_key
from .routes import _norm_node_type, _validate_optional_source_pdf_url
from .schema import (
    MAX_CODE_PDF_BYTES,
    MAX_ZIP_UNCOMPRESSED_BYTES,
    _SAFE_FILENAME_RE,
)

router = APIRouter()
logger = logging.getLogger(__name__)

MAX_IMPORT_FILES = 50
MAX_IMPORT_URLS = 50


from .url_discovery import (
    _fetch_public_pdf_bytes,
    _unpack_pdf_zip,
)

_MAX_TREE_DEPTH = 10
_MAX_TREE_NODES = 2000


def _upsert_section_tree(
    conn,
    chap_id: int,
    nodes: list[dict],
    parent_id: int | None,
    overwrite_existing: bool,
    user: dict,
    stats: dict,
    raw_by_key: dict[tuple[str, str], tuple[str, bytes]],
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
        ntype = _norm_node_type(sec.get("node_type") or ("series" if sec.get("children") else "section"))
        art = str(sec.get("article") or "").strip()
        body = str(sec.get("body") or "").strip()
        ord_ref = str(sec.get("ordinance_ref") or "").strip()
        eff_date = str(sec.get("effective_date") or "").strip()
        summary = str(sec.get("summary") or "").strip()
        src_url = _validate_optional_source_pdf_url(str(sec.get("source_pdf_url") or ""))
        child_nodes = sec.get("children") if isinstance(sec.get("children"), list) else []

        existing_sec = conn.execute(
            "SELECT id, parent_id, node_type, title, article, body, ordinance_ref, effective_date, object_key, source_pdf_url "
            "FROM code_sections WHERE chapter_id = %s AND LOWER(section_number) = LOWER(%s)",
            (chap_id, sec_num),
        ).fetchone()

        if existing_sec and existing_sec[0] == parent_id:
            sec_num = f"{sec_num}-sub"
            existing_sec = conn.execute(
                "SELECT id, parent_id, node_type, title, article, body, ordinance_ref, effective_date, object_key, source_pdf_url "
                "FROM code_sections WHERE chapter_id = %s AND LOWER(section_number) = LOWER(%s)",
                (chap_id, sec_num),
            ).fetchone()

        if existing_sec and not overwrite_existing:
            stats["sections_skipped"] += 1
            sec_id = existing_sec[0]
        elif existing_sec:
            sec_id = existing_sec[0]
            from .routes import _validate_parent_ref
            _validate_parent_ref(conn, chap_id, sec_id, parent_id)
            next_title = existing_sec[3] if (existing_sec[3] and title.startswith("Section ")) else (title or existing_sec[3])
            next_art = art or existing_sec[4] or ""
            next_body = body if (child_nodes or body) else (existing_sec[5] or "")
            next_ord = ord_ref or existing_sec[6] or ""
            next_eff = eff_date or existing_sec[7] or ""
            next_src = src_url or existing_sec[9] or ""
            conn.execute(
                "UPDATE code_sections SET parent_id = %s, node_type = %s, title = %s, article = %s, body = %s, "
                "ordinance_ref = %s, effective_date = %s, source_pdf_url = %s, updated_at = now() WHERE id = %s",
                (parent_id, ntype, next_title, next_art, next_body, next_ord, next_eff, next_src, sec_id),
            )
            if next_body != (existing_sec[5] or "") or next_title != existing_sec[3]:
                conn.execute(
                    "INSERT INTO code_revisions (section_id, ordinance_number, effective_date, change_summary, previous_body, new_body, edited_by) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                    (sec_id, next_ord, next_eff, f"Imported PDF ({sec.get('source_filename', 'upload.pdf')})", existing_sec[5], next_body, user["username"]),
                )
            if parent_id is None:
                stats["sections_updated"] += 1
            else:
                stats["children_updated"] += 1
        else:
            next_sort += 1
            srow = conn.execute(
                "INSERT INTO code_sections (chapter_id, parent_id, node_type, section_number, article, title, summary, body, ordinance_ref, effective_date, source_pdf_url, sort_order, is_published) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
                (chap_id, parent_id, ntype, sec_num, art, title, summary, body, ord_ref, eff_date, src_url, next_sort, is_published),
            ).fetchone()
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

        if parent_id is None:
            staged_keys = stats.get("_staged_keys") or {}
            pre_staged_key = staged_keys.get((ch_key, sec_num.lower()))
            if pre_staged_key:
                old_obj = existing_sec[8] if existing_sec else ""
                conn.execute("UPDATE code_sections SET object_key = %s WHERE id = %s", (pre_staged_key, sec_id))
                if old_obj and old_obj != pre_staged_key:
                    stats.setdefault("_old_keys", []).append(old_obj)

        if child_nodes:
            _upsert_section_tree(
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
    raw_by_key: dict[tuple[str, str], tuple[str, bytes]] | None = None,
    raw_bytes: bytes | None = None,
    safe_fname: str = "",
    source_pdf_url: str = "",
    fallback_title: str = "",
) -> None:
    is_single = parsed.get("kind") == "section"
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
            bucket_chap["sections"].append(sec_copy)
            if is_single and raw_by_key is not None and raw_bytes is not None and safe_fname:
                raw_by_key[(ch_key, sec_copy["section_number"].lower())] = (safe_fname, raw_bytes)


def _commit_chapters_tree(
    conn,
    merged_chapters: list[dict],
    target_chap_info: dict | None,
    overwrite_existing: bool,
    publish_immediately: bool,
    user: dict,
    stats: dict,
    raw_by_key: dict[tuple[str, str], tuple[str, bytes]],
) -> None:
    existing_chaps = {
        r[1].strip().lower(): (r[0], r[1], r[2])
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
            crow = conn.execute(
                "INSERT INTO code_chapters (code_prefix, title, sort_order, is_published) "
                "VALUES (%s, %s, %s, %s) RETURNING id",
                (ch.get("code_prefix") or "General", ch.get("title") or "City Code", next_chap_sort, publish_immediately),
            ).fetchone()
            chap_id = crow[0]
            existing_chaps[ch_key] = (chap_id, ch.get("code_prefix"), ch.get("title"))
            stats["chapters_created"] += 1

        _upsert_section_tree(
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


@router.post("/sections/{section_id}/pdf")
async def upload_section_pdf(
    section_id: int,
    file: UploadFile = File(...),
    auto_extract: bool = Form(True),
    split_children: bool = Form(True),
    enable_ocr: bool = Form(True),
    override_reason: str = Form("", max_length=500),
    user: dict = Depends(require_permission("codification.manage")),
):
    require_not_demo_mode("Uploading code section PDFs")
    raw = await file.read(MAX_CODE_PDF_BYTES + 1)
    if len(raw) > MAX_CODE_PDF_BYTES:
        raise HTTPException(status_code=413, detail="PDF exceeds 50 MB limit")
    if not raw.startswith(b"%PDF-"):
        raise HTTPException(status_code=400, detail="Uploaded file must be a valid PDF")

    orig_name = _SAFE_FILENAME_RE.sub("_", (file.filename or "section.pdf").strip()) or "section.pdf"

    def _upload_and_commit() -> dict:
        from ..pdf_companions import enforce_pdf_upload_policy, mark_companion_stale_if_changed

        with pool.connection() as pre_conn:
            if not pre_conn.execute("SELECT 1 FROM code_sections WHERE id = %s", (section_id,)).fetchone():
                raise HTTPException(status_code=404, detail="Section not found")
            enforce_pdf_upload_policy(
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
        with staged_object(_storage(), _bucket(), obj_key, io.BytesIO(raw), length=len(raw), content_type="application/pdf"):
            parsed_body = ""
            parsed_ord = ""
            parsed_eff = ""
            parsed_art = ""
            parsed_children: list[dict] = []
            used_ocr = False
            ocr_pages: list[int] = []
            pages = 0

            if auto_extract:
                try:
                    parsed = parse_code_pdf(raw, orig_name, split_children, enable_ocr)
                    pages = int(parsed.get("pages") or 0)
                    used_ocr = bool(parsed.get("used_ocr"))
                    ocr_pages = list(parsed.get("ocr_pages") or [])
                    all_secs = [s for ch in parsed.get("chapters", []) for s in ch.get("sections", [])]
                    if len(all_secs) == 1:
                        parsed_body = (all_secs[0].get("body") or "").strip()
                        parsed_ord = all_secs[0].get("ordinance_ref") or ""
                        parsed_eff = all_secs[0].get("effective_date") or ""
                        parsed_art = all_secs[0].get("article") or ""
                        parsed_children = list(all_secs[0].get("children") or [])
                    else:
                        doc_info = extract_pdf_document(raw, enable_ocr)
                        pages = int(doc_info.get("page_count") or pages)
                        used_ocr = bool(doc_info.get("used_ocr"))
                        ocr_pages = list(doc_info.get("ocr_pages") or [])
                        parsed_body = clean_pdf_pages(doc_info["pages_text"])
                        meta = extract_ordinance_metadata(parsed_body, orig_name)
                        parsed_ord = meta["ordinance_ref"]
                        parsed_eff = meta["effective_date"]
                except Exception:
                    parsed_body = ""

            children_created = 0
            with pool.connection() as conn:
                old = conn.execute(
                    "SELECT chapter_id, object_key, body, ordinance_ref, effective_date, article, node_type "
                    "FROM code_sections WHERE id = %s FOR UPDATE",
                    (section_id,),
                ).fetchone()
                if not old:
                    raise HTTPException(status_code=404, detail="Section not found")
                chap_id = old[0]
                old_key = old[1] or ""
                if parsed_body or parsed_children:
                    next_ord = old[3] or parsed_ord
                    next_eff = old[4] or parsed_eff
                    next_art = old[5] or parsed_art
                    next_ntype = "series" if parsed_children else (old[6] or "section")
                    conn.execute(
                        "UPDATE code_sections SET object_key = %s, node_type = %s, body = %s, ordinance_ref = %s, effective_date = %s, article = %s, updated_at = now() WHERE id = %s",
                        (obj_key, next_ntype, parsed_body, next_ord, next_eff, next_art, section_id),
                    )
                    conn.execute(
                        "INSERT INTO code_revisions (section_id, ordinance_number, effective_date, change_summary, previous_body, new_body, edited_by) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                        (section_id, next_ord, next_eff, f"Uploaded & auto-extracted PDF: {orig_name}", old[2], parsed_body, user["username"]),
                    )
                    if parsed_children:
                        stats = {"sections_created": 0, "sections_updated": 0, "sections_skipped": 0, "children_created": 0, "children_updated": 0, "warnings": []}
                        _upsert_section_tree(conn, chap_id, parsed_children, section_id, True, user, stats, {}, "")
                        children_created = stats["children_created"]
                else:
                    next_ord = old[3]
                    next_eff = old[4]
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
        if old_key and old_key != obj_key:
            _remove_storage_objects([old_key])
        return {
            "ok": True,
            "has_uploaded_pdf": True,
            "extracted": bool(parsed_body or parsed_children),
            "pages": pages,
            "used_ocr": used_ocr,
            "ocr_pages": ocr_pages,
            "children_created": children_created,
            "body": parsed_body,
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
            "id": r[0], "ordinance_number": r[1], "effective_date": r[2],
            "change_summary": r[3], "previous_body": r[4], "new_body": r[5],
            "edited_by": r[6], "created_at": r[7].isoformat() if r[7] else None,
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
        obj_key, src_url = row[0], (row[1] or "").strip()
        pdf_bytes: bytes | None = None
        if obj_key:
            obj = _storage().get_object(_bucket(), obj_key)
            try:
                pdf_bytes = obj.read(MAX_CODE_PDF_BYTES + 1)
            finally:
                obj.close()
                obj.release_conn()
            if len(pdf_bytes) > MAX_CODE_PDF_BYTES:
                raise ValueError("Stored PDF exceeds size limit")
        elif src_url.startswith(("https://", "http://")):
            pdf_bytes = _fetch_public_pdf_bytes(src_url)
        else:
            raise ValueError("No uploaded PDF or source PDF URL on this section")

        doc_info = extract_pdf_document(pdf_bytes, enable_ocr=enable_ocr)
        pages_text = doc_info["pages_text"]
        if raw:
            combined = "\n\n".join(t for t in pages_text if t)
        else:
            combined = clean_pdf_pages(pages_text)
        meta = extract_ordinance_metadata(combined, src_url)
        return {
            "text": combined,
            "pages": doc_info["page_count"],
            "used_ocr": doc_info["used_ocr"],
            "ocr_pages": doc_info["ocr_pages"],
            "ordinance_ref": meta["ordinance_ref"],
            "effective_date": meta["effective_date"],
            "subsection_count": count_subsections(combined),
        }

    try:
        return await run_in_threadpool(_run_extract)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception:
        import logging
        logging.getLogger(__name__).warning("Could not extract PDF text for section %s", section_id, exc_info=True)
        raise HTTPException(status_code=400, detail="Could not extract PDF text")


class SectionBodyIn(BaseModel):
    body: str | None = Field(default=None, max_length=200000)


@router.post("/sections/{section_id}/reformat")
def reformat_section_body(
    section_id: int,
    apply: bool = False,
    payload: SectionBodyIn | None = Body(default=None),
    user: dict = Depends(require_permission("codification.manage")),
):
    if apply:
        require_not_demo_mode("Reformatting code sections")
    with pool.connection() as conn:
        q = (
            "SELECT body, ordinance_ref, effective_date FROM code_sections WHERE id = %s FOR UPDATE"
            if apply
            else "SELECT body, ordinance_ref, effective_date FROM code_sections WHERE id = %s"
        )
        row = conn.execute(q, (section_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Section not found")
        cur_body, cur_ord, cur_eff = row[0] or "", row[1] or "", row[2] or ""
        source_body = payload.body if (payload is not None and payload.body is not None) else cur_body
        cleaned = clean_pdf_pages([source_body])
        meta = extract_ordinance_metadata(cleaned)
        next_ord = cur_ord or meta["ordinance_ref"]
        next_eff = cur_eff or meta["effective_date"]
        if apply and (cleaned != cur_body or next_ord != cur_ord or next_eff != cur_eff):
            conn.execute(
                "UPDATE code_sections SET body = %s, ordinance_ref = %s, effective_date = %s, updated_at = now() WHERE id = %s",
                (cleaned, next_ord, next_eff, section_id),
            )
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
        "applied": apply,
    }


@router.post("/sections/{section_id}/split")
def split_section_into_children_endpoint(
    section_id: int,
    apply: bool = False,
    payload: SectionBodyIn | None = Body(default=None),
    user: dict = Depends(require_permission("codification.manage")),
):
    if apply:
        require_not_demo_mode("Splitting code sections")
    with pool.connection() as conn:
        q = (
            "SELECT chapter_id, section_number, body, ordinance_ref, effective_date FROM code_sections WHERE id = %s FOR UPDATE"
            if apply
            else "SELECT chapter_id, section_number, body, ordinance_ref, effective_date FROM code_sections WHERE id = %s"
        )
        row = conn.execute(q, (section_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Section not found")
        chap_id, sec_num, cur_body, cur_ord, cur_eff = row[0], row[1], row[2] or "", row[3] or "", row[4] or ""
        source_body = payload.body if (payload is not None and payload.body is not None) else cur_body
        cleaned = clean_pdf_pages([source_body])
        preamble, children, scheme = split_section_body_into_children(cleaned, parent_number=sec_num)

        created = 0
        updated = 0
        if apply and len(children) >= 2:
            meta = extract_ordinance_metadata(cleaned)
            next_ord = cur_ord or meta["ordinance_ref"]
            next_eff = cur_eff or meta["effective_date"]
            conn.execute(
                "UPDATE code_sections SET node_type = 'series', body = %s, ordinance_ref = %s, effective_date = %s, updated_at = now() WHERE id = %s",
                (preamble, next_ord, next_eff, section_id),
            )
            conn.execute(
                "INSERT INTO code_revisions (section_id, ordinance_number, effective_date, change_summary, previous_body, new_body, edited_by) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (section_id, next_ord, next_eff, f"Split into {len(children)} child sections ({scheme})", cur_body, preamble, user["username"]),
            )
            stats = {"sections_created": 0, "sections_updated": 0, "sections_skipped": 0, "children_created": 0, "children_updated": 0, "warnings": []}
            _upsert_section_tree(conn, chap_id, children, section_id, True, user, stats, {}, "")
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
        "children_count": len(children),
        "children": [
            {"section_number": c["section_number"], "title": c["title"], "body_length": len(c.get("body") or "")}
            for c in children
        ],
        "children_created": created,
        "children_updated": updated,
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
        if s.get("source_pdf_url"):
            item["source_pdf_url"] = s["source_pdf_url"]
        out.append(item)
    return (out, count)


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
    return {"id": crow[0], "code_prefix": crow[1], "title": crow[2]}


@router.post("/import-pdfs")
async def import_code_pdfs(
    files: list[UploadFile] = File(...),
    commit: bool = Form(False),
    target_chapter_id: int | None = Form(None),
    overwrite_existing: bool = Form(True),
    split_children: bool = Form(True),
    enable_ocr: bool = Form(True),
    publish_immediately: bool = Form(True),
    override_tree_json: str | None = Form(None, max_length=2 * 1024 * 1024),
    user: dict = Depends(require_permission("codification.manage")),
):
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

    def _process_import() -> dict:
        merged_chapters: list[dict] = []
        chap_by_key: dict[str, dict] = {}
        warnings: list[str] = []
        files_processed = 0
        ocr_files = 0
        ocr_pages_total = 0
        raw_by_key: dict[tuple[str, str], tuple[str, bytes]] = {}
        target_chap_info = _resolve_target_chapter(target_chapter_id)

        pdf_entries: list[tuple[str, str, bytes]] = []
        total_pdf_bytes = 0
        for orig_label, safe_fname, raw in uploaded_inputs:
            if orig_label.lower().endswith(".zip") or raw[:4] == b"PK\x03\x04":
                for inner_name, inner_bytes in _unpack_pdf_zip(raw, orig_label, warnings):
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

        for orig_label, safe_fname, raw in pdf_entries:
            parsed = parse_code_pdf(raw, orig_label, split_children, enable_ocr)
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
                raw_by_key=raw_by_key,
                raw_bytes=raw,
                safe_fname=safe_fname,
            )

        if commit and override_tree_json:
            if len(override_tree_json) > 2 * 1024 * 1024:
                raise HTTPException(status_code=413, detail="override_tree_json exceeds maximum size")
            try:
                custom_chapters = json.loads(override_tree_json)
                if not isinstance(custom_chapters, list):
                    raise ValueError("override_tree_json must be a JSON array")
                merged_chapters = [ch for ch in custom_chapters if isinstance(ch, dict) and isinstance(ch.get("sections"), list)]
            except Exception:
                logger.warning("Invalid override_tree_json payload during bulk PDF import", exc_info=True)
                raise HTTPException(status_code=400, detail="Invalid override_tree_json")

        if not commit:
            return _build_preview_payload(merged_chapters, files_processed, ocr_files, ocr_pages_total, warnings)

        stats: dict = {
            "chapters_created": 0,
            "sections_created": 0,
            "sections_updated": 0,
            "sections_skipped": 0,
            "children_created": 0,
            "children_updated": 0,
            "warnings": warnings,
        }
        staged_keys: dict[tuple[str, str], str] = {}
        old_keys_to_remove: list[str] = []
        with ExitStack() as stack:
            storage_client = _storage()
            bucket = _bucket()
            for k, (raw_name, raw_bytes) in raw_by_key.items():
                obj_key = tenant_object_key(f"codification/bulk/{uuid.uuid4().hex[:12]}_{raw_name}")
                stack.enter_context(
                    staged_object(storage_client, bucket, obj_key, io.BytesIO(raw_bytes), length=len(raw_bytes), content_type="application/pdf")
                )
                staged_keys[k] = obj_key
            stats["_staged_keys"] = staged_keys

            with pool.connection() as conn:
                _commit_chapters_tree(
                    conn, merged_chapters, target_chap_info, overwrite_existing, publish_immediately, user, stats, {}
                )
                old_keys_to_remove = stats.pop("_old_keys", [])
                stats.pop("_staged_keys", None)
                stats.pop("_node_counter", None)
                record_audit(
                    user["username"],
                    "codification.import_pdfs",
                    "code_chapters",
                    target_chapter_id if target_chapter_id is not None else "all",
                    f"Imported {files_processed} PDF(s): created={stats['sections_created']}, updated={stats['sections_updated']}",
                    conn=conn,
                )

        if old_keys_to_remove:
            _remove_storage_objects(old_keys_to_remove)

        return {
            "mode": "committed",
            "files_processed": files_processed,
            "ocr_files": ocr_files,
            "ocr_pages": ocr_pages_total,
            **stats,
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
    return {"mode": "committed", **stats}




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
            raw = _fetch_public_pdf_bytes(url)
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
        **stats,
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


