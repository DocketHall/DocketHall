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

"""One action on many selected City Code sections: publish, delete, move, or read their text again."""
import logging
from typing import cast

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from ...registry.file_use import remove_unused_files
from ...audit import record_audit, record_event
from ...auth.config import require_not_demo_mode
from ...auth.sessions import require_permission
from ...db import pool
from ...db.rows import Conn, Row
from .queries import insert_publishing_revisions
from .bulk_workers import _reextract_single_section, _split_or_reformat_row
from .pictures import collect_section_image_keys
from .published import note_visible, publicly_visible_ids, with_all_below
from .queries import sections_without_text
from .services import announce_published_sections
from .questions import ask_to_change_many
from ...text.words import counted
from .staff_answers import BulkSectionResultOut

router = APIRouter()
logger = logging.getLogger(__name__)


class BulkSectionActionIn(BaseModel):
    section_ids: list[int] = Field(..., max_length=500)
    action: str = Field(..., max_length=120)
    include_descendants: bool = True
    target_chapter_id: int | None = None
    enable_ocr: bool = True
    split_children: bool = True


_ALLOWED_BULK_ACTIONS = {"publish", "unpublish", "reformat", "split", "reextract", "move_chapter", "delete"}
MAX_BULK_REEXTRACT_SECTIONS = 50


def _outcome(action: str, affected: int = 0, skipped: int = 0, failed: list[dict] | None = None) -> dict:
    """The answer of an action that reads no PDFs."""
    return {
        "action": action, "affected": affected, "skipped": skipped, "children_created": 0, "children_updated": 0,
        "ocr_used_count": 0, "failed": failed or [],
    }


def _set_published(conn: Conn, action: str, raw_ids: list[int], target_ids: list[int], user: dict, *, nested: bool) -> dict:
    pub_val = action == "publish"
    empty = sections_without_text(conn, target_ids) if pub_val else []
    target_ids = sorted(set(target_ids) - {r["id"] for r in empty})
    family = with_all_below(conn, target_ids) if pub_val else []
    visible_before = publicly_visible_ids(conn, family)
    if not pub_val:
        note_visible(conn, with_all_below(conn, target_ids))
    # The history of each section that changes says when, and by whom.
    insert_publishing_revisions(conn, target_ids, publish=pub_val, by=user["username"])
    res = conn.execute(
        "UPDATE code_sections SET is_published = %s, updated_at = now() WHERE id = ANY(%s)",
        (pub_val, target_ids),
    )
    affected = res.rowcount or 0
    if pub_val:
        shown = publicly_visible_ids(conn, family) - visible_before
        # The change is made first, so that it can be counted. The question takes it back.
        ask_to_change_many(conn, action, raw_ids, nested=nested, published=shown & set(target_ids), also_shown=len(shown - set(target_ids)))
        announce_published_sections(conn, shown & set(target_ids))
    record_audit(
        user["username"],
        f"codification.bulk_{action}",
        "code_sections",
        f"{len(raw_ids)}_selected",
        f"Bulk {action}: {counted(affected, 'section')} affected",
        conn=conn,
    )
    return _outcome(action, affected, failed=[
        {"id": r["id"], "section_number": r["section_number"], "error": "It has no text and no PDF, so it was not published"}
        for r in empty
    ])


def _delete_sections(conn: Conn, raw_ids: list[int], user: dict) -> tuple[int, list[str]]:
    """Returns how many chosen sections were deleted, and the stored files to remove."""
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
        f"Bulk delete: {counted(deleted_count, 'root section')} deleted ({counted(len(obj_keys_to_remove), 'stored object')})",
        conn=conn,
    )
    return deleted_count, obj_keys_to_remove


def _move_subtree(conn: Conn, root: Row, subtree_ids: list[int], target_chapter_id: int) -> int:
    """Move one section and what is under it, all or nothing. Returns how many sections moved."""
    sid, old_pid = root["id"], root["parent_id"]
    with conn.transaction():
        if old_pid is not None:
            conn.execute("UPDATE code_sections SET parent_id = NULL WHERE id = %s", (sid,))
        res = conn.execute(
            "UPDATE code_sections SET chapter_id = %s, updated_at = now() WHERE id = ANY(%s)",
            (target_chapter_id, subtree_ids),
        )
    return res.rowcount or 0


def _move_to_chapter(conn: Conn, action: str, target_chapter_id: int, raw_ids: list[int], user: dict) -> dict:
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
        sid, snum = root["id"], root["section_number"]
        if root["chapter_id"] == target_chapter_id:
            skipped += 1
            continue
        subtree_ids = with_all_below(conn, [sid])
        note_visible(conn, subtree_ids)
        try:
            affected += _move_subtree(conn, root, subtree_ids, target_chapter_id)
        except Exception:
            logger.warning("Failed moving code section %s to chapter %s", sid, target_chapter_id, exc_info=True)
            failed.append({"id": sid, "section_number": snum, "error": f"Conflict moving section {snum} to target chapter"})
    record_audit(
        user["username"],
        "codification.bulk_move_chapter",
        "code_chapters",
        target_chapter_id,
        f"Bulk move_chapter to chapter #{target_chapter_id}: {counted(affected, 'section')} moved, {skipped} skipped, {len(failed)} failed",
        conn=conn,
    )
    return _outcome(action, affected, skipped, failed)


def _section_rows(conn: Conn, target_ids: list[int]) -> list[Row]:
    return conn.execute(
        "SELECT id, chapter_id, section_number, article, body, ordinance_ref, effective_date, source_pdf_url, object_key, "
        "       (SELECT COUNT(*) FROM code_sections c WHERE c.parent_id = code_sections.id) AS child_count "
        "FROM code_sections WHERE id = ANY(%s) ORDER BY sort_order ASC, id ASC",
        (target_ids,),
    ).fetchall()


def _has_pdf(row: Row) -> bool:
    return bool(row["object_key"] or (row["source_pdf_url"] or "").strip().startswith(("http://", "https://")))


def _reextract_row(
    row: Row, body: BulkSectionActionIn, user: dict, tree_stats: dict
) -> tuple[bool, bool, str | None]:
    """Read one section's PDF again. Returns whether it changed, whether OCR was used, and why it failed."""
    try:
        changed, used_ocr = _reextract_single_section(row, body.split_children, body.enable_ocr, user, tree_stats)
    except ValueError as exc:
        return (False, False, str(exc))
    except HTTPException as exc:
        return (False, False, str(exc.detail))
    except Exception:
        logger.warning("Failed bulk reextract for section %s", row["id"], exc_info=True)
        return (False, False, "Failed to re-extract PDF")
    return (changed, used_ocr, None)


def _split_or_reformat(row: Row, action: str, user: dict, tree_stats: dict) -> tuple[bool, str | None]:
    """Split or reformat one section's text. Returns whether it changed, and why it failed."""
    try:
        outcome = _split_or_reformat_row(
            row["id"],
            row["chapter_id"],
            row["section_number"],
            row["body"] or "",
            row["ordinance_ref"] or "",
            row["effective_date"],
            (row["source_pdf_url"] or "").strip(),
            int(row["child_count"] or 0) > 0,
            allow_split=(action == "split"),
            allow_reformat=(action == "reformat"),
            user=user,
            tree_stats=tree_stats,
        )
    except HTTPException as exc:
        return (False, str(exc.detail))
    return (outcome == action or (action == "reformat" and outcome == "reformatted"), None)


def _rewrite_sections(
    body: BulkSectionActionIn, action: str, raw_ids: list[int], rows: list[Row], user: dict
) -> dict:
    """Reextract, split or reformat each section in turn, so one that fails does not stop the others."""
    affected = 0
    skipped = 0
    ocr_used_count = 0
    failed: list[dict] = []
    tree_stats = {"sections_created": 0, "sections_updated": 0, "sections_skipped": 0, "children_created": 0, "children_updated": 0, "warnings": []}

    for row in rows:
        if action == "reextract":
            if not _has_pdf(row):
                skipped += 1
                continue
            changed, used_ocr, error = _reextract_row(row, body, user, tree_stats)
            ocr_used_count += used_ocr
        else:
            changed, error = _split_or_reformat(row, action, user, tree_stats)
        if error is not None:
            failed.append({"id": row["id"], "section_number": row["section_number"], "error": error})
        elif changed:
            affected += 1
        else:
            skipped += 1

    record_event(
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


def _refuse_impossible(conn: Conn, action: str, target_ids: list[int], target_chapter_id: int | None) -> None:
    """Refuse the whole request before anybody is asked about it."""
    if action == "reextract" and sum(1 for r in _section_rows(conn, target_ids) if _has_pdf(r)) > MAX_BULK_REEXTRACT_SECTIONS:
        raise ValueError(f"Bulk reextract is limited to at most {MAX_BULK_REEXTRACT_SECTIONS} PDF sections per request")
    if action == "move_chapter":
        if target_chapter_id is None:
            raise ValueError("target_chapter_id is required for move_chapter")
        if not conn.execute("SELECT id FROM code_chapters WHERE id = %s", (target_chapter_id,)).fetchone():
            raise ValueError("Target chapter not found")


def _bulk_section_action_worker(body: BulkSectionActionIn, user: dict) -> dict:
    action = (body.action or "").strip().lower()
    raw_ids = sorted({int(x) for x in body.section_ids if int(x) > 0})
    if not raw_ids:
        return _outcome(action)

    obj_keys_to_remove: list[str] = []
    deleted_count = 0
    with pool.connection() as conn:
        target_ids = with_all_below(conn, raw_ids) if body.include_descendants else raw_ids
        if not target_ids:
            return _outcome(action)
        _refuse_impossible(conn, action, target_ids, body.target_chapter_id)
        if action != "publish":
            ask_to_change_many(conn, action, raw_ids, nested=body.include_descendants, target_chapter_id=body.target_chapter_id)
        if action in ("publish", "unpublish"):
            return _set_published(conn, action, raw_ids, target_ids, user, nested=body.include_descendants)
        if action == "move_chapter":
            return _move_to_chapter(conn, action, cast(int, body.target_chapter_id), raw_ids, user)
        if action == "delete":
            deleted_count, obj_keys_to_remove = _delete_sections(conn, raw_ids, user)
        else:
            rows = _section_rows(conn, target_ids)

    if action == "delete":
        if obj_keys_to_remove:
            remove_unused_files(obj_keys_to_remove)
        return _outcome(action, deleted_count)
    return _rewrite_sections(body, action, raw_ids, rows, user)


@router.post("/sections/bulk-action", response_model=BulkSectionResultOut, response_model_exclude_unset=True)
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
