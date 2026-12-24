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
import hashlib
import io
import logging
from typing import Any
import uuid

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from ...audit import record_audit
from ...auth.config import require_not_demo_mode
from ...auth.sessions import require_permission
from ...db import pool
from ...pdf.separate_process import PdfJobError
from ...pdf_accessibility import companions as pdf_companions
from ...pdf_accessibility.companions import mark_companion_stale_if_changed
from ...rate_limit import is_rate_limiting_enabled, rate_limiter
from ...rows import returned_row
from ...storage import document_bucket, document_storage, remove_storage_objects, staged_object
from ...tenancy import get_current_tenant_slug, tenant_object_key
from .import_saving import upsert_section_tree
from .parser import (
    clean_pdf_pages,
    count_subsections,
    extract_ordinance_metadata,
    extract_pdf_document,
    parse_code_pdf,
    split_section_body_into_children,
)
from .schema import MAX_CODE_PDF_BYTES, _SAFE_FILENAME_RE
from .services import require_printable, require_unchanged
from .url_discovery import fetch_public_pdf_bytes

router = APIRouter()
logger = logging.getLogger(__name__)


def _attached_without_text(exc: Exception) -> str:
    if isinstance(exc, HTTPException):
        return f"The PDF was attached, but its text was not used. {exc.detail}"
    return "The PDF was attached, but its text could not be extracted."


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
                    require_printable(parsed_body)
                except Exception as exc:
                    logger.warning("Could not extract text from PDF uploaded to section %s", section_id, exc_info=True)
                    parsed_body = ""
                    parsed_children = []
                    warnings = [_attached_without_text(exc)]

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
                originals = pdf_companions.forget_originals(conn, "codification", [section_id])
                updated_at = returned_row(conn.execute(
                    "SELECT updated_at FROM code_sections WHERE id = %s", (section_id,)
                ))[0].isoformat()
        remove_storage_objects(originals)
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
            require_printable(cleaned)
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
            require_printable(preamble)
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
