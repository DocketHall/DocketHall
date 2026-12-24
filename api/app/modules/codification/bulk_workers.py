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

import logging

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from psycopg import sql
from pydantic import BaseModel, Field

from ...storage import document_bucket, document_storage, remove_storage_objects
from ...audit import record_audit
from ...auth.config import require_not_demo_mode
from ...auth.sessions import require_permission
from .parser import (
    clean_pdf_pages,
    extract_ordinance_metadata,
    format_page_list,
    parse_code_pdf,
    split_section_body_into_children,
)
from ...db import pool
from .schema import MAX_CODE_PDF_BYTES

router = APIRouter()
logger = logging.getLogger(__name__)


from .url_discovery import fetch_public_pdf_bytes
from .import_saving import upsert_section_tree
from .published import publicly_visible_ids
from .services import announce_published_sections, require_printable
from .pictures import collect_section_image_keys
from ...rows import Row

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
            raw_bytes = obj.read(MAX_CODE_PDF_BYTES + 1)
        finally:
            obj.close()
            obj.release_conn()
        if len(raw_bytes) > MAX_CODE_PDF_BYTES:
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
                f"Kept the existing text: PDF page(s) {format_page_list(parsed['unread_pages'])} could not be read"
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
        next_eff = cur_eff or sec_data.get("effective_date") or ""
        next_ntype = "series" if next_kids else "section"
    else:
        next_body = ""
        next_kids = all_secs
        next_art = cur_art or ""
        next_ord = cur_ord or ""
        next_eff = cur_eff or ""
        next_ntype = "series"

    with pool.connection() as conn:
        conn.execute(
            "UPDATE code_sections SET node_type = %s, article = %s, body = %s, ordinance_ref = %s, effective_date = %s, updated_at = now() WHERE id = %s",
            (next_ntype, next_art, next_body, next_ord, next_eff, sec_id),
        )
        conn.execute(
            "INSERT INTO code_revisions (section_id, ordinance_number, effective_date, change_summary, previous_body, new_body, edited_by) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (
                sec_id,
                next_ord,
                next_eff,
                f"Auto-imported from linked PDF ({'OCR, ' if used_ocr else ''}{len(next_kids)} child sections)",
                cur_body or "",
                next_body,
                user["username"],
            ),
        )
        if next_kids:
            upsert_section_tree(conn, chap_id, next_kids, sec_id, True, user, tree_stats, {}, "")
    return (True, used_ocr)


def _split_or_reformat_row(
    sec_id: int,
    chap_id: int,
    sec_num: str,
    cur_body: str,
    cur_ord: str,
    cur_eff: str,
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
            next_eff = cur_eff or meta["effective_date"]
            with pool.connection() as conn:
                conn.execute(
                    "UPDATE code_sections SET node_type = 'series', body = %s, ordinance_ref = %s, effective_date = %s, updated_at = now() WHERE id = %s",
                    (preamble, next_ord, next_eff, sec_id),
                )
                conn.execute(
                    "INSERT INTO code_revisions (section_id, ordinance_number, effective_date, change_summary, previous_body, new_body, edited_by) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                    (sec_id, next_ord, next_eff, f"Split monolith into {len(split_kids)} child sections ({scheme})", cur_body, preamble, user["username"]),
                )
                upsert_section_tree(conn, chap_id, split_kids, sec_id, True, user, tree_stats, {}, "")
            return "split"
    if allow_reformat:
        meta = extract_ordinance_metadata(cleaned, src_url)
        next_ord = cur_ord or meta["ordinance_ref"]
        next_eff = cur_eff or meta["effective_date"]
        if cleaned != cur_body or next_ord != cur_ord or next_eff != cur_eff:
            require_printable(cleaned)
            with pool.connection() as conn:
                conn.execute(
                    "UPDATE code_sections SET body = %s, ordinance_ref = %s, effective_date = %s, updated_at = now() WHERE id = %s",
                    (cleaned, next_ord, next_eff, sec_id),
                )
                conn.execute(
                    "INSERT INTO code_revisions (section_id, ordinance_number, effective_date, change_summary, previous_body, new_body, edited_by) "
                    "VALUES (%s, %s, %s, 'Batch reformatted code text', %s, %s, %s)",
                    (sec_id, next_ord, next_eff, cur_body, cleaned, user["username"]),
                )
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
            except HTTPException as exc:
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
                    cur_eff or "",
                    src,
                    has_children,
                    allow_split=(body.split_children and body.split_existing_monoliths),
                    allow_reformat=body.reformat_existing,
                    user=user,
                    tree_stats=tree_stats,
                )
            except HTTPException as exc:
                failed.append({"id": sec_id, "section_number": sec_num, "error": str(exc.detail)})
                continue
            if outcome in ("split", "reformatted"):
                reformatted += 1
            else:
                skipped += 1

    record_audit(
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


@router.post("/import-linked-pdfs")
async def bulk_import_linked_pdfs(
    body: BulkImportLinkedIn,
    user: dict = Depends(require_permission("codification.manage")),
):
    # audit-exempt: _run_bulk_linked_worker calls record_audit()
    require_not_demo_mode("Bulk external PDF import")
    return await run_in_threadpool(_run_bulk_linked_worker, body, user)


class BulkSectionActionIn(BaseModel):
    section_ids: list[int] = Field(..., max_length=500)
    action: str = Field(..., max_length=120)
    include_descendants: bool = True
    target_chapter_id: int | None = None
    enable_ocr: bool = True
    split_children: bool = True


_ALLOWED_BULK_ACTIONS = {"publish", "unpublish", "reformat", "split", "reextract", "move_chapter", "delete"}
MAX_BULK_REEXTRACT_SECTIONS = 50


def _bulk_section_action_worker(body: BulkSectionActionIn, user: dict) -> dict:  # noqa: C901, PLR0912, PLR0915
    action = (body.action or "").strip().lower()
    raw_ids = sorted({int(x) for x in body.section_ids if int(x) > 0})
    if not raw_ids:
        return {"action": action, "affected": 0, "skipped": 0, "children_created": 0, "children_updated": 0, "ocr_used_count": 0, "failed": []}

    obj_keys_to_remove: list[str] = []
    deleted_count = 0
    with pool.connection() as conn:
        if body.include_descendants:
            target_ids = [
                r[0]
                for r in conn.execute(
                    "WITH RECURSIVE sub AS ("
                    "  SELECT id FROM code_sections WHERE id = ANY(%s) "
                    "  UNION "
                    "  SELECT cs.id FROM code_sections cs JOIN sub ON cs.parent_id = sub.id"
                    ") SELECT id FROM sub",
                    (raw_ids,),
                ).fetchall()
            ]
        else:
            target_ids = raw_ids

        if not target_ids:
            return {"action": action, "affected": 0, "skipped": 0, "children_created": 0, "children_updated": 0, "ocr_used_count": 0, "failed": []}

        if action in ("publish", "unpublish"):
            pub_val = action == "publish"
            visible_before = publicly_visible_ids(conn, target_ids) if pub_val else set()
            res = conn.execute(
                "UPDATE code_sections SET is_published = %s, updated_at = now() WHERE id = ANY(%s)",
                (pub_val, target_ids),
            )
            affected = res.rowcount or 0
            if pub_val:
                announce_published_sections(conn, publicly_visible_ids(conn, target_ids) - visible_before)
            record_audit(
                user["username"],
                f"codification.bulk_{action}",
                "code_sections",
                f"{len(raw_ids)}_selected",
                f"Bulk {action}: {affected} section(s) affected",
                conn=conn,
            )
            return {"action": action, "affected": affected, "skipped": 0, "children_created": 0, "children_updated": 0, "ocr_used_count": 0, "failed": []}

        if action == "delete":
            del_rows = conn.execute(
                "WITH RECURSIVE sub AS ("
                "  SELECT id, object_key FROM code_sections WHERE id = ANY(%s) "
                "  UNION "
                "  SELECT cs.id, cs.object_key FROM code_sections cs JOIN sub ON cs.parent_id = sub.id"
                ") SELECT id, object_key FROM sub",
                (raw_ids,),
            ).fetchall()
            deleted_section_ids = [r["id"] for r in del_rows]
            obj_keys_to_remove = [r["object_key"] for r in del_rows if r["object_key"]]
            if deleted_section_ids:
                obj_keys_to_remove.extend(collect_section_image_keys(deleted_section_ids))
            # Deleting selected top/chosen IDs cascades to their descendants
            res = conn.execute("DELETE FROM code_sections WHERE id = ANY(%s)", (raw_ids,))
            deleted_count = res.rowcount or 0
            record_audit(
                user["username"],
                "codification.bulk_delete",
                "code_sections",
                f"{len(raw_ids)}_selected",
                f"Bulk delete: {deleted_count} root section(s) deleted ({len(obj_keys_to_remove)} stored object(s))",
                conn=conn,
            )

        if action == "move_chapter":
            if body.target_chapter_id is None:
                raise ValueError("target_chapter_id is required for move_chapter")
            crow = conn.execute("SELECT id FROM code_chapters WHERE id = %s", (body.target_chapter_id,)).fetchone()
            if not crow:
                raise ValueError("Target chapter not found")
            sel_set = set(raw_ids)
            sel_rows = conn.execute(
                "SELECT id, chapter_id, parent_id, section_number FROM code_sections WHERE id = ANY(%s) ORDER BY sort_order ASC, id ASC",
                (raw_ids,),
            ).fetchall()
            # Process roots of the selected subset (nodes whose parent isn't also selected)
            roots = [r for r in sel_rows if r["parent_id"] not in sel_set]
            affected = 0
            skipped = 0
            failed: list[dict] = []
            for root in roots:
                sid, old_cid = root["id"], root["chapter_id"]
                old_pid, snum = root["parent_id"], root["section_number"]
                if old_cid == body.target_chapter_id:
                    skipped += 1
                    continue
                subtree_ids = [
                    r[0]
                    for r in conn.execute(
                        "WITH RECURSIVE sub AS ("
                        "  SELECT id FROM code_sections WHERE id = %s "
                        "  UNION "
                        "  SELECT cs.id FROM code_sections cs JOIN sub ON cs.parent_id = sub.id"
                        ") SELECT id FROM sub",
                        (sid,),
                    ).fetchall()
                ]
                try:
                    with conn.transaction():
                        if old_pid is not None:
                            conn.execute("UPDATE code_sections SET parent_id = NULL WHERE id = %s", (sid,))
                        res = conn.execute(
                            "UPDATE code_sections SET chapter_id = %s, updated_at = now() WHERE id = ANY(%s)",
                            (body.target_chapter_id, subtree_ids),
                        )
                        affected += res.rowcount or 0
                except Exception:
                    logger.warning("Failed moving code section %s to chapter %s", sid, body.target_chapter_id, exc_info=True)
                    failed.append({"id": sid, "section_number": snum, "error": f"Conflict moving section {snum} to target chapter"})
            record_audit(
                user["username"],
                "codification.bulk_move_chapter",
                "code_chapters",
                body.target_chapter_id,
                f"Bulk move_chapter to chapter #{body.target_chapter_id}: {affected} section(s) moved, {skipped} skipped, {len(failed)} failed",
                conn=conn,
            )
            return {"action": action, "affected": affected, "skipped": skipped, "children_created": 0, "children_updated": 0, "ocr_used_count": 0, "failed": failed}

        if action != "delete":
            rows = conn.execute(
                "SELECT id, chapter_id, section_number, article, body, ordinance_ref, effective_date, source_pdf_url, object_key, "
                "       (SELECT COUNT(*) FROM code_sections c WHERE c.parent_id = code_sections.id) AS child_count "
                "FROM code_sections WHERE id = ANY(%s) ORDER BY sort_order ASC, id ASC",
                (target_ids,),
            ).fetchall()

    if action == "delete":
        if obj_keys_to_remove:
            remove_storage_objects(obj_keys_to_remove)
        return {"action": action, "affected": deleted_count, "skipped": 0, "children_created": 0, "children_updated": 0, "ocr_used_count": 0, "failed": []}

    if action == "reextract":
        extractable_count = sum(
            1 for r in rows
            if r["object_key"] or (r["source_pdf_url"] or "").strip().startswith(("http://", "https://"))
        )
        if extractable_count > MAX_BULK_REEXTRACT_SECTIONS:
            raise ValueError(
                f"Bulk reextract is limited to at most {MAX_BULK_REEXTRACT_SECTIONS} PDF sections per request"
            )

    affected = 0
    skipped = 0
    ocr_used_count = 0
    failed = []
    tree_stats = {"sections_created": 0, "sections_updated": 0, "sections_skipped": 0, "children_created": 0, "children_updated": 0, "warnings": []}

    for row in rows:
        sec_id, chap_id, sec_num = row["id"], row["chapter_id"], row["section_number"]
        cur_body, cur_ord, cur_eff = row["body"], row["ordinance_ref"], row["effective_date"]
        src_url, obj_key, child_count = row["source_pdf_url"], row["object_key"], row["child_count"]
        has_children = int(child_count or 0) > 0
        src = (src_url or "").strip()
        if action == "reextract":
            if not (obj_key or src.startswith(("http://", "https://"))):
                skipped += 1
                continue
            try:
                did_imp, used_ocr = _reextract_single_section(row, body.split_children, body.enable_ocr, user, tree_stats)
                if used_ocr:
                    ocr_used_count += 1
                if did_imp:
                    affected += 1
                else:
                    skipped += 1
            except ValueError as exc:
                failed.append({"id": sec_id, "section_number": sec_num, "error": str(exc)})
            except HTTPException as exc:
                failed.append({"id": sec_id, "section_number": sec_num, "error": str(exc.detail)})
            except Exception:
                logger.warning("Failed bulk reextract for section %s", sec_id, exc_info=True)
                failed.append({"id": sec_id, "section_number": sec_num, "error": "Failed to re-extract PDF"})
        else:
            try:
                outcome = _split_or_reformat_row(
                    sec_id,
                    chap_id,
                    sec_num,
                    cur_body or "",
                    cur_ord or "",
                    cur_eff or "",
                    src,
                    has_children,
                    allow_split=(action == "split"),
                    allow_reformat=(action == "reformat"),
                    user=user,
                    tree_stats=tree_stats,
                )
            except HTTPException as exc:
                failed.append({"id": sec_id, "section_number": sec_num, "error": str(exc.detail)})
                continue
            if outcome == action or (action == "split" and outcome == "split") or (action == "reformat" and outcome == "reformatted"):
                affected += 1
            else:
                skipped += 1

    record_audit(
        user["username"],
        f"codification.bulk_{action}",
        "code_sections",
        f"{len(raw_ids)}_selected",
        f"Bulk {action}: {affected} affected, {skipped} skipped, {len(failed)} failed",
    )
    return {
        "action": action,
        "affected": affected,
        "skipped": skipped,
        "children_created": tree_stats["children_created"],
        "children_updated": tree_stats["children_updated"],
        "ocr_used_count": ocr_used_count,
        "failed": failed,
        "warnings": tree_stats["warnings"],
    }


@router.post("/sections/bulk-action")
async def bulk_section_action(
    body: BulkSectionActionIn,
    user: dict = Depends(require_permission("codification.manage")),
):
    # audit-exempt: _bulk_section_action_worker calls record_audit()
    action = (body.action or "").strip().lower()
    if action not in _ALLOWED_BULK_ACTIONS:
        raise HTTPException(status_code=400, detail=f"Unsupported bulk action: {body.action}")
    require_not_demo_mode("Bulk code section modification")
    try:
        return await run_in_threadpool(_bulk_section_action_worker, body, user)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
