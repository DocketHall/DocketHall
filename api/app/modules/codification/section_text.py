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

"""The text of one section: from its PDF, tidied, or split into sections of its own; and its history."""
from datetime import date
from dataclasses import dataclass, field
import hashlib
import io
import logging
from typing import Any
import uuid

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from ...values.dates import day_from, day_text
from ...registry.file_use import remove_unused_files
from ...audit import record_audit
from ...auth.config import require_not_demo_mode
from ...auth.sessions import require_permission
from ...db import pool
from ...processes.separate_process import PdfJobError
from ...pdf_accessibility import companions as pdf_companions
from ...pdf_accessibility.companions import mark_companion_stale_if_changed
from ...limits.rate_limit import is_rate_limiting_enabled, rate_limiter
from ...saving.two_editors import ask_before_overwriting
from ...db.rows import Conn, Row, returned_row
from ...storage import CODE_PDF, document_bucket, document_storage, read_upload, staged_object, validate_document_upload
from ...tenancy import get_current_tenant_slug, tenant_object_key
from .queries import insert_revision
from .import_saving import upsert_section_tree
from .parser import (
    clean_pdf_pages,
    count_subsections,
    extract_ordinance_metadata,
    extract_pdf_document,
    parse_code_pdf,
    split_section_body_into_children,
)
from .schema import _SAFE_FILENAME_RE
from .services import require_printable
from .url_discovery import fetch_public_pdf_bytes
from .questions import ask_to_split
from ...text.words import counted
from .staff_answers import (
    SectionPdfTextOut, SectionReformattedOut, SectionPdfOut, SectionRevisionOut,
    SectionSplitOut,
)

router = APIRouter()
logger = logging.getLogger(__name__)


def _attached_without_text(exc: Exception) -> str:
    if isinstance(exc, HTTPException):
        return f"The PDF was attached, but its text was not used. {exc.detail}"
    return "The PDF was attached, but its text could not be extracted."


@dataclass
class _Extracted:
    """What was read from an uploaded PDF. All of it is empty when nothing was, or could be, read."""

    body: str = ""
    ordinance_ref: str = ""
    effective_date: date | None = None
    article: str = ""
    children: list[dict] = field(default_factory=list)
    used_ocr: bool = False
    ocr_pages: list[int] = field(default_factory=list)
    pages: int = 0
    unread_pages: list[int] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _read_parsed(found: _Extracted, parsed: dict, orig_name: str) -> None:
    """Fill ``found`` from the parser's result. A PDF of several sections becomes one text."""
    found.pages = int(parsed.get("pages") or 0)
    found.used_ocr = bool(parsed.get("used_ocr"))
    found.ocr_pages = list(parsed.get("ocr_pages") or [])
    found.unread_pages = list(parsed.get("unread_pages") or [])
    found.warnings = list(parsed.get("warnings") or [])
    all_secs = [s for ch in parsed.get("chapters", []) for s in ch.get("sections", [])]
    if len(all_secs) == 1:
        found.body = (all_secs[0].get("body") or "").strip()
        found.ordinance_ref = all_secs[0].get("ordinance_ref") or ""
        found.effective_date = day_from(all_secs[0].get("effective_date"))
        found.article = all_secs[0].get("article") or ""
        found.children = list(all_secs[0].get("children") or [])
    else:
        found.body = clean_pdf_pages(parsed.get("pages_text") or [])
        meta = extract_ordinance_metadata(found.body, orig_name)
        found.ordinance_ref = meta["ordinance_ref"]
        found.effective_date = day_from(meta["effective_date"])
    require_printable(found.body)


def _extract_text(section_id: int, raw: bytes, orig_name: str, split_children: bool, enable_ocr: bool) -> _Extracted:
    """The PDF is attached even when its text cannot be used, so a failure here is only a warning."""
    found = _Extracted()
    try:
        _read_parsed(found, parse_code_pdf(raw, orig_name, split_children, enable_ocr), orig_name)
    except Exception as exc:
        logger.warning("Could not extract text from PDF uploaded to section %s", section_id, exc_info=True)
        found.body = ""
        found.children = []
        found.warnings = [_attached_without_text(exc)]
    return found


def _ask_before_new_text(conn: Conn, section_id: int) -> None:
    """Asked before the PDF is read, which can take minutes, and again when its text is saved. So it says nothing of the
    new text."""
    ask_before_overwriting(conn, "code_sections", {"body": ""}, {"id": section_id})


def _check_upload(section_id: int, raw: bytes, orig_name: str, replace_text: bool, user: dict) -> tuple[Row, dict[str, Any]]:
    """The section as it is now, and how the file did."""
    with pool.connection() as pre_conn:
        current = pre_conn.execute("SELECT body FROM code_sections WHERE id = %s", (section_id,)).fetchone()
        if not current:
            raise HTTPException(status_code=404, detail="Section not found")
        if replace_text:
            _ask_before_new_text(pre_conn, section_id)
        check = pdf_companions.enforce_pdf_upload_policy(
            pre_conn,
            user,
            "codification",
            section_id,
            raw,
            filename=orig_name,
        )
    return current, check


def _keep_existing_text(old: Row, found: _Extracted, replace_text: bool) -> bool:
    """Drop the extracted text when the section already has its own, and say so if it did."""
    has_text = (old["body"] or "").strip()
    if not (has_text and (found.body or found.children) and (found.unread_pages or not replace_text)):
        return False
    found.body, found.children = "", []
    if found.unread_pages:
        found.warnings.append("The existing section text was kept because the PDF could not be read in full.")
    return True


def _save_extracted_text(
    conn: Conn, section_id: int, obj_key: str, orig_name: str, old: Row, found: _Extracted, user: dict
) -> tuple[str, date | None, int]:
    """Replace the section's text. Returns its ordinance, its date and the number of sections made inside it."""
    next_ord = old["ordinance_ref"] or found.ordinance_ref
    next_eff = old["effective_date"] or found.effective_date
    next_art = old["article"] or found.article
    next_ntype = "series" if found.children else (old["node_type"] or "section")
    conn.execute(
        "UPDATE code_sections SET object_key = %s, node_type = %s, body = %s, ordinance_ref = %s, effective_date = %s, article = %s, updated_at = now() WHERE id = %s",
        (obj_key, next_ntype, found.body, next_ord, next_eff, next_art, section_id),
    )
    insert_revision(conn, {
        "section_id": section_id, "ordinance_number": next_ord, "effective_date": next_eff,
        "change_summary": f"Uploaded & auto-extracted PDF: {orig_name}", "previous_body": old["body"], "new_body": found.body,
        "edited_by": user["username"],
    })
    if not found.children:
        return next_ord, next_eff, 0
    stats: dict[str, Any] = {"sections_created": 0, "sections_updated": 0, "sections_skipped": 0, "children_created": 0, "children_updated": 0, "warnings": []}
    upsert_section_tree(conn, old["chapter_id"], found.children, section_id, True, user, stats, {}, "")
    found.warnings.extend(stats["warnings"])
    return next_ord, next_eff, stats["children_created"]


def _attach_pdf_only(conn: Conn, section_id: int, obj_key: str, orig_name: str, user: dict) -> None:
    conn.execute("UPDATE code_sections SET object_key = %s, updated_at = now() WHERE id = %s", (obj_key, section_id))
    insert_revision(conn, {
        "section_id": section_id, "change_summary": f"Uploaded PDF: {orig_name}", "edited_by": user["username"],
    })


def _save_section_pdf(
    section_id: int,
    raw: bytes,
    orig_name: str,
    obj_key: str,
    found: _Extracted,
    replace_text: bool,
    check: dict[str, Any],
    user: dict,
) -> tuple[dict, str, list[str]]:
    """Attach the stored PDF to the section, with its text if wanted.

    Returns what changed, the key of the PDF it replaces, and the originals to remove.
    """
    with pool.connection() as conn:
        old = conn.execute(
            "SELECT chapter_id, object_key, body, ordinance_ref, effective_date, article, node_type "
            "FROM code_sections WHERE id = %s FOR UPDATE",
            (section_id,),
        ).fetchone()
        if not old:
            raise HTTPException(status_code=404, detail="Section not found")
        final_body = old["body"] or ""
        text_kept = _keep_existing_text(old, found, replace_text)
        children_created = 0
        if found.body or found.children:
            _ask_before_new_text(conn, section_id)
            final_body = found.body
            next_ord, next_eff, children_created = _save_extracted_text(
                conn, section_id, obj_key, orig_name, old, found, user
            )
        else:
            next_ord = old["ordinance_ref"]
            next_eff = old["effective_date"]
            _attach_pdf_only(conn, section_id, obj_key, orig_name, user)
        record_audit(
            user["username"],
            "codification.section_pdf_uploaded",
            "code_sections",
            section_id,
            f"Uploaded PDF '{orig_name}' (extracted={bool(found.body or found.children)}, children={children_created})",
            conn=conn,
        )
        mark_companion_stale_if_changed(conn, "codification", section_id, hashlib.sha256(raw).hexdigest())
        originals = pdf_companions.forget_originals(conn, "codification", [section_id])
        pdf_companions.record_override(conn, user, "codification", section_id, check)
        updated_at = returned_row(conn.execute(
            "SELECT updated_at FROM code_sections WHERE id = %s", (section_id,)
        ))[0].isoformat()
    changed = {
        "text_kept": text_kept,
        "children_created": children_created,
        "body": final_body,
        "updated_at": updated_at,
        "ordinance_ref": next_ord,
        "effective_date": day_text(next_eff),
    }
    return changed, old["object_key"] or "", originals


def _store_section_pdf(
    section_id: int,
    raw: bytes,
    orig_name: str,
    *,
    auto_extract: bool,
    replace_text: bool,
    split_children: bool,
    enable_ocr: bool,
    user: dict,
) -> dict:
    current, check = _check_upload(section_id, raw, orig_name, replace_text, user)
    obj_key = tenant_object_key(f"codification/{section_id}/{uuid.uuid4().hex[:12]}_{orig_name}")
    with staged_object(document_storage(), document_bucket(), obj_key, io.BytesIO(raw), length=len(raw), content_type="application/pdf"):
        found = _Extracted()
        if auto_extract and (replace_text or not (current["body"] or "").strip()):
            found = _extract_text(section_id, raw, orig_name, split_children, enable_ocr)
        changed, old_key, originals = _save_section_pdf(
            section_id, raw, orig_name, obj_key, found, replace_text, check, user
        )
    remove_unused_files(originals)
    if old_key and old_key != obj_key:
        remove_unused_files([old_key])
    return {
        "ok": True,
        "has_uploaded_pdf": True,
        "extracted": bool(found.body or found.children),
        "pages": found.pages,
        "used_ocr": found.used_ocr,
        "ocr_pages": found.ocr_pages,
        "unread_pages": found.unread_pages,
        "warnings": found.warnings,
        **changed,
    }


@router.post("/sections/{section_id}/pdf", response_model=SectionPdfOut, response_model_exclude_unset=True)
async def upload_section_pdf(
    section_id: int,
    file: UploadFile = File(...),
    auto_extract: bool = Form(True),
    replace_text: bool = Form(False),
    split_children: bool = Form(True),
    enable_ocr: bool = Form(True),
    user: dict = Depends(require_permission("codification.manage")),
):
    """Attach a PDF to a section. Its text fills an empty section; existing text is replaced only with ``replace_text``."""
    # audit-exempt: _save_section_pdf calls record_audit()
    require_not_demo_mode("Uploading code section PDFs")
    raw = await read_upload(file, CODE_PDF)
    await run_in_threadpool(validate_document_upload, file.filename or "", raw, kind=CODE_PDF)

    orig_name = _SAFE_FILENAME_RE.sub("_", (file.filename or "section.pdf").strip()) or "section.pdf"
    return await run_in_threadpool(
        _store_section_pdf,
        section_id,
        raw,
        orig_name,
        auto_extract=auto_extract,
        replace_text=replace_text,
        split_children=split_children,
        enable_ocr=enable_ocr,
        user=user,
    )


@router.get(
    "/sections/{section_id}/revisions", response_model=list[SectionRevisionOut], response_model_exclude_unset=True,
)
def list_section_revisions(section_id: int, _: dict = Depends(require_permission("codification.manage"))):
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT id, ordinance_number, effective_date, change_summary, previous_body, new_body, edited_by, created_at "
            "FROM code_revisions WHERE section_id = %s ORDER BY id DESC",
            (section_id,),
        ).fetchall()
    return [
        {
            "id": r["id"], "ordinance_number": r["ordinance_number"], "effective_date": day_text(r["effective_date"]),
            "change_summary": r["change_summary"], "previous_body": r["previous_body"], "new_body": r["new_body"],
            "edited_by": r["edited_by"], "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        }
        for r in rows
    ]


@router.post(
    "/sections/{section_id}/extract-pdf", response_model=SectionPdfTextOut, response_model_exclude_unset=True,
)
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
                pdf_bytes = obj.read(CODE_PDF.max_bytes + 1)
            finally:
                obj.close()
                obj.release_conn()
            if len(pdf_bytes) > CODE_PDF.max_bytes:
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
    except PdfJobError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.warning("Could not extract PDF text for section %s", section_id, exc_info=True)
        raise HTTPException(status_code=400, detail="Could not extract PDF text") from exc


def _limit_text_parsing(user: dict) -> None:
    """Hold each account to 30 reformat or split runs a minute; every run parses the whole section."""
    if not is_rate_limiting_enabled():
        return
    key = f"{get_current_tenant_slug()}:{user['username']}"
    allowed, _, retry_after = rate_limiter.check("codification_text_parsing", key, 30, 60)
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail="Too many reformat or split requests. Please wait a moment and try again.",
            headers={"Retry-After": str(retry_after)},
        )


class SectionBodyIn(BaseModel):
    body: str | None = Field(default=None, max_length=500000)


@router.post(
    "/sections/{section_id}/reformat", response_model=SectionReformattedOut, response_model_exclude_unset=True,
)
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
        cur_body, cur_ord, cur_eff = row["body"] or "", row["ordinance_ref"] or "", row["effective_date"]
        updated_at = row["updated_at"]
        source_body = payload.body if (payload is not None and payload.body is not None) else cur_body
        if apply:
            ask_before_overwriting(conn, "code_sections", {"body": source_body}, {"id": section_id})
        cleaned = clean_pdf_pages([source_body])
        meta = extract_ordinance_metadata(cleaned)
        next_ord = cur_ord or meta["ordinance_ref"]
        next_eff = cur_eff or day_from(meta["effective_date"])
        if apply and (cleaned != cur_body or next_ord != cur_ord or next_eff != cur_eff):
            require_printable(cleaned)
            updated_at = returned_row(conn.execute(
                "UPDATE code_sections SET body = %s, ordinance_ref = %s, effective_date = %s, updated_at = now() WHERE id = %s RETURNING updated_at",
                (cleaned, next_ord, next_eff, section_id),
            ))[0]
            insert_revision(conn, {
                "section_id": section_id, "ordinance_number": next_ord, "effective_date": next_eff,
                "change_summary": "Reformatted code text", "previous_body": cur_body, "new_body": cleaned,
                "edited_by": user["username"],
            })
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
        "effective_date": day_text(next_eff),
        "subsection_count": count_subsections(cleaned),
        "updated_at": updated_at.isoformat(),
        "applied": apply,
    }


@router.post(
    "/sections/{section_id}/split",
    response_model=SectionSplitOut, response_model_exclude_unset=True,
)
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
        chap_id, sec_num, cur_body, cur_ord, cur_eff = row["chapter_id"], row["section_number"], row["body"] or "", row["ordinance_ref"] or "", row["effective_date"]
        updated_at = row["updated_at"]
        source_body = payload.body if (payload is not None and payload.body is not None) else cur_body
        if apply:
            ask_before_overwriting(conn, "code_sections", {"body": source_body}, {"id": section_id})
        cleaned = clean_pdf_pages([source_body])
        preamble, children, scheme = split_section_body_into_children(cleaned, parent_number=sec_num)

        created = 0
        updated = 0
        meta = extract_ordinance_metadata(cleaned)
        next_ord = cur_ord or meta["ordinance_ref"]
        next_eff = cur_eff or day_from(meta["effective_date"])
        if apply and len(children) >= 2:
            ask_to_split(sec_num, len(children))
            require_printable(preamble)
            updated_at = returned_row(conn.execute(
                "UPDATE code_sections SET node_type = 'series', body = %s, ordinance_ref = %s, effective_date = %s, updated_at = now() WHERE id = %s RETURNING updated_at",
                (preamble, next_ord, next_eff, section_id),
            ))[0]
            insert_revision(conn, {
                "section_id": section_id, "ordinance_number": next_ord, "effective_date": next_eff,
                "change_summary": f"Split into {len(children)} child sections ({scheme})", "previous_body": cur_body,
                "new_body": preamble, "edited_by": user["username"],
            })
            stats: dict[str, Any] = {"sections_created": 0, "sections_updated": 0, "sections_skipped": 0, "children_created": 0, "children_updated": 0, "warnings": []}
            upsert_section_tree(conn, chap_id, children, section_id, True, user, stats, {}, "")
            created = stats["children_created"]
            updated = stats["children_updated"]
            record_audit(
                user["username"],
                "codification.section_split",
                "code_sections",
                section_id,
                f"Split section {sec_num} into {counted(len(children), 'child section')} (created={created}, updated={updated})",
                conn=conn,
            )

    return {
        "id": section_id,
        "scheme": scheme,
        "preamble": preamble,
        "ordinance_ref": next_ord,
        "effective_date": day_text(next_eff),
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
