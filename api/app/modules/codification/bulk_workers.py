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

"""Importing the PDFs that City Code sections link to, and tidying or splitting their text.

The actions on selected sections, in ``bulk_actions``, use the same two steps.
"""

from datetime import date
import logging

from fastapi import APIRouter, Depends
from fastapi.concurrency import run_in_threadpool
from psycopg import sql
from pydantic import BaseModel, Field

from ...refusals import Refusal
from ...values.dates import day_from
from ...storage import CODE_PDF, document_bucket, document_storage
from ...audit import record_event
from ...auth.config import require_not_demo_mode
from ...auth.sessions import require_permission
from .queries import insert_revision
from .parser import (
    clean_pdf_pages,
    extract_ordinance_metadata,
    parse_code_pdf,
    split_section_body_into_children,
)
from ...db import pool
from .staff_answers import LinkedPdfSyncOut

router = APIRouter()
logger = logging.getLogger(__name__)


from .url_discovery import fetch_public_pdf_bytes
from .import_saving import upsert_section_tree
from .services import require_printable
from ...db.rows import Row
from .questions import ask_to_sync
from ...pdf.check_report import named_pages

def _reextract_single_section(
    row_tuple: Row,
    split_children: bool,
    enable_ocr: bool,
    user: dict,
    tree_stats: dict,
) -> tuple[bool, bool]:
    """Download/read linked or uploaded PDF for a single section row and update tree. Returns (updated, used_ocr)."""
    sec_id, chap_id, sec_num = row_tuple["id"], row_tuple["chapter_id"], row_tuple["section_number"]
    cur_art, cur_body, cur_ord = row_tuple["article"], row_tuple["body"], row_tuple["ordinance_ref"]
    cur_eff, src_url, obj_key = row_tuple["effective_date"], row_tuple["source_pdf_url"], row_tuple["object_key"]
    src = (src_url or "").strip()
    if obj_key:
        obj = document_storage().get_object(document_bucket(), obj_key)
        try:
            raw_bytes = obj.read(CODE_PDF.max_bytes + 1)
        finally:
            obj.close()
            obj.release_conn()
        if len(raw_bytes) > CODE_PDF.max_bytes:
            raise ValueError("Stored PDF exceeds size limit")
        fname = obj_key.rsplit("/", 1)[-1]
    elif src.startswith(("http://", "https://")):
        require_not_demo_mode("External PDF fetching")
        raw_bytes = fetch_public_pdf_bytes(src)
        fname = src.rsplit("/", 1)[-1]
    else:
        return (False, False)

    parsed = parse_code_pdf(raw_bytes, fname, split_children=split_children, enable_ocr=enable_ocr)
    used_ocr = bool(parsed.get("used_ocr"))
    all_secs = [s for ch in parsed.get("chapters", []) for s in ch.get("sections", [])]
    if not all_secs:
        return (False, used_ocr)
    if parsed.get("unread_pages"):
        if (cur_body or "").strip():
            raise ValueError(
                f"Kept the existing text: PDF {named_pages(parsed['unread_pages'])} could not be read"
            )
        tree_stats["warnings"].extend(f"Section {sec_num}: {w}" for w in parsed.get("warnings") or [])

    if len(all_secs) == 1:
        sec_data = all_secs[0]
        next_body = require_printable((sec_data.get("body") or "").strip())
        next_kids = list(sec_data.get("children") or [])
        if not next_body and not next_kids:
            return (False, used_ocr)
        next_art = cur_art or sec_data.get("article") or ""
        next_ord = cur_ord or sec_data.get("ordinance_ref") or ""
        next_eff = cur_eff or day_from(sec_data.get("effective_date"))
        next_ntype = "series" if next_kids else "section"
    else:
        next_body = ""
        next_kids = all_secs
        next_art = cur_art or ""
        next_ord = cur_ord or ""
        next_eff = cur_eff
        next_ntype = "series"

    with pool.connection() as conn:
        conn.execute(
            "UPDATE code_sections SET node_type = %s, article = %s, body = %s, ordinance_ref = %s, effective_date = %s, updated_at = now() WHERE id = %s",
            (next_ntype, next_art, next_body, next_ord, next_eff, sec_id),
        )
        insert_revision(conn, {
            "section_id": sec_id, "ordinance_number": next_ord, "effective_date": next_eff,
            "change_summary": f"Auto-imported from linked PDF ({'OCR, ' if used_ocr else ''}{len(next_kids)} child sections)",
            "previous_body": cur_body or "", "new_body": next_body, "edited_by": user["username"],
        })
        if next_kids:
            upsert_section_tree(conn, chap_id, next_kids, sec_id, True, user, tree_stats, {}, "")
    return (True, used_ocr)


def _split_or_reformat_row(
    sec_id: int,
    chap_id: int,
    sec_num: str,
    cur_body: str,
    cur_ord: str,
    cur_eff: date | None,
    src_url: str,
    has_children: bool,
    allow_split: bool,
    allow_reformat: bool,
    user: dict,
    tree_stats: dict,
) -> str:
    """Split monolith body into children and/or clean existing text. Returns 'split' | 'reformatted' | 'skipped'."""
    if not (cur_body or "").strip():
        return "skipped"
    cleaned = clean_pdf_pages([cur_body])
    if allow_split and not has_children:
        preamble, split_kids, scheme = split_section_body_into_children(cleaned, parent_number=sec_num)
        if len(split_kids) >= 2:
            require_printable(preamble)
            meta = extract_ordinance_metadata(cleaned, src_url)
            next_ord = cur_ord or meta["ordinance_ref"]
            next_eff = cur_eff or day_from(meta["effective_date"])
            with pool.connection() as conn:
                conn.execute(
                    "UPDATE code_sections SET node_type = 'series', body = %s, ordinance_ref = %s, effective_date = %s, updated_at = now() WHERE id = %s",
                    (preamble, next_ord, next_eff, sec_id),
                )
                insert_revision(conn, {
                    "section_id": sec_id, "ordinance_number": next_ord, "effective_date": next_eff,
                    "change_summary": f"Split monolith into {len(split_kids)} child sections ({scheme})", "previous_body": cur_body,
                    "new_body": preamble, "edited_by": user["username"],
                })
                upsert_section_tree(conn, chap_id, split_kids, sec_id, True, user, tree_stats, {}, "")
            return "split"
    if allow_reformat:
        meta = extract_ordinance_metadata(cleaned, src_url)
        next_ord = cur_ord or meta["ordinance_ref"]
        next_eff = cur_eff or day_from(meta["effective_date"])
        if cleaned != cur_body or next_ord != cur_ord or next_eff != cur_eff:
            require_printable(cleaned)
            with pool.connection() as conn:
                conn.execute(
                    "UPDATE code_sections SET body = %s, ordinance_ref = %s, effective_date = %s, updated_at = now() WHERE id = %s",
                    (cleaned, next_ord, next_eff, sec_id),
                )
                insert_revision(conn, {
                    "section_id": sec_id, "ordinance_number": next_ord, "effective_date": next_eff,
                    "change_summary": "Batch reformatted code text", "previous_body": cur_body, "new_body": cleaned,
                    "edited_by": user["username"],
                })
            return "reformatted"
    return "skipped"


class BulkImportLinkedIn(BaseModel):
    chapter_id: int | None = None
    only_empty: bool = True
    reformat_existing: bool = True
    split_children: bool = True
    enable_ocr: bool = True
    split_existing_monoliths: bool = True
    limit: int = Field(50, ge=1, le=50)
    offset: int = Field(0, ge=0)


def _run_bulk_linked_worker(body: BulkImportLinkedIn, user: dict) -> dict:
    where = sql.SQL("WHERE parent_id IS NULL AND chapter_id = %s ") if body.chapter_id is not None else sql.SQL("WHERE parent_id IS NULL ")
    params = (body.chapter_id, body.limit, body.offset) if body.chapter_id is not None else (body.limit, body.offset)
    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL(
                "SELECT id, chapter_id, section_number, article, body, ordinance_ref, effective_date, source_pdf_url, object_key, "
                "       (SELECT COUNT(*) FROM code_sections c WHERE c.parent_id = code_sections.id) AS child_count, "
                "       COUNT(*) OVER () AS total "
                "FROM code_sections {}ORDER BY sort_order ASC, id ASC LIMIT %s OFFSET %s"
            ).format(where),
            params,
        ).fetchall()
    ask_to_sync(len(rows), only_empty=body.only_empty, rewrites=body.reformat_existing or (body.split_children and body.split_existing_monoliths))

    imported = 0
    reformatted = 0
    ocr_used_count = 0
    skipped = 0
    failed: list[dict] = []
    tree_stats = {"sections_created": 0, "sections_updated": 0, "sections_skipped": 0, "children_created": 0, "children_updated": 0, "warnings": []}

    for row in rows:
        sec_id, sec_num, cur_body = row["id"], row["section_number"], row["body"]
        chap_id, cur_ord, cur_eff = row["chapter_id"], row["ordinance_ref"], row["effective_date"]
        src_url, obj_key, child_count = row["source_pdf_url"], row["object_key"], row["child_count"]
        has_body = bool((cur_body or "").strip())
        has_children = int(child_count or 0) > 0
        src = (src_url or "").strip()

        if (obj_key or src.startswith(("http://", "https://"))) and (not body.only_empty or (not has_body and not has_children)):
            try:
                did_imp, used_ocr = _reextract_single_section(row, body.split_children, body.enable_ocr, user, tree_stats)
                if used_ocr:
                    ocr_used_count += 1
                if did_imp:
                    imported += 1
                else:
                    skipped += 1
            except ValueError as exc:
                failed.append({"id": sec_id, "section_number": sec_num, "error": str(exc)})
            except Refusal as exc:
                failed.append({"id": sec_id, "section_number": sec_num, "error": str(exc.detail)})
            except Exception:
                logger.warning("Failed bulk linked PDF import for section %s", sec_id, exc_info=True)
                failed.append({"id": sec_id, "section_number": sec_num, "error": "Failed to fetch or parse PDF"})
        else:
            try:
                outcome = _split_or_reformat_row(
                    sec_id,
                    chap_id,
                    sec_num,
                    cur_body or "",
                    cur_ord or "",
                    cur_eff,
                    src,
                    has_children,
                    allow_split=(body.split_children and body.split_existing_monoliths),
                    allow_reformat=body.reformat_existing,
                    user=user,
                    tree_stats=tree_stats,
                )
            except Refusal as exc:
                failed.append({"id": sec_id, "section_number": sec_num, "error": str(exc.detail)})
                continue
            if outcome in ("split", "reformatted"):
                reformatted += 1
            else:
                skipped += 1

    record_event(
        user["username"],
        "codification.bulk_import_linked_pdfs",
        "code_chapters",
        body.chapter_id if body.chapter_id is not None else "all",
        f"Imported {imported}, reformatted {reformatted}, skipped {skipped}, failed {len(failed)}",
    )
    next_offset = body.offset + len(rows)
    total = rows[0]["total"] if rows else body.offset
    return {
        "total": total,
        "next_offset": next_offset if next_offset < total else None,
        "warnings": tree_stats["warnings"],
        "imported": imported,
        "children_created": tree_stats["children_created"],
        "children_updated": tree_stats["children_updated"],
        "ocr_used_count": ocr_used_count,
        "reformatted": reformatted,
        "skipped": skipped,
        "failed": failed,
    }


@router.post("/import-linked-pdfs", response_model=LinkedPdfSyncOut, response_model_exclude_unset=True)
async def bulk_import_linked_pdfs(
    body: BulkImportLinkedIn,
    user: dict = Depends(require_permission("codification.manage")),
):
    # audit-exempt: _run_bulk_linked_worker calls record_audit()
    require_not_demo_mode("Bulk external PDF import")
    return await run_in_threadpool(_run_bulk_linked_worker, body, user)
