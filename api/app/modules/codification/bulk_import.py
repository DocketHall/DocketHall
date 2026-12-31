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

"""Bulk import of the City Code from PDFs, zip files, addresses or a reviewed tree: preview it, or save it.

Each import takes three steps: ``import_reading`` reads the documents, ``import_matching`` finds the chapter and
section each part belongs to, and ``import_saving`` saves them.
"""
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from ...audit import record_audit
from ...auth.config import require_not_demo_mode
from ...auth.sessions import require_permission
from ...db import pool
from ...storage import CODE_IMPORT
from ...text.words import counted
from ...storage.reading import undo_codes_in_name
from .import_matching import resolve_target_chapter
from .import_reading import (
    MAX_IMPORT_FILES,
    ReadDocuments,
    chapters_with_sections,
    preview,
    read_files,
    read_url,
    unpacked_pdfs,
    use_reviewed_tree,
)
from .import_saving import commit_chapters_tree, new_stats, public_stats, source_pdfs
from .schema import MAX_ZIP_UNCOMPRESSED_BYTES, _SAFE_FILENAME_RE
from ...saving.ask_first import MIN_REASON
from ...values.field_errors import field_error
from .questions import ask_to_import
from .staff_answers import CodePdfImportOut, CodeTreeImportOut, CodeUrlImportOut

router = APIRouter()

MAX_IMPORT_URLS = 50
MAX_OVERRIDE_TREE_BYTES = 20 * 1024 * 1024


def _committed(read: ReadDocuments, stats: dict) -> dict:
    return {
        "mode": "committed",
        "files_processed": read.files_processed,
        "ocr_files": read.ocr_files,
        "ocr_pages": read.ocr_pages,
        "failed": read.failed,
        **public_stats(stats),
    }


def _check_reason(reason: str) -> None:
    if 0 < len(reason.strip()) < MIN_REASON:
        raise field_error(f"Write at least {MIN_REASON} characters, or leave it blank.", "failing_pdfs_reason")


async def _read_uploads(files: list[UploadFile]) -> list[tuple[str, str, bytes]]:
    """The name as sent, a safe name and the bytes of each file, up to one limit for all of them."""
    uploaded_inputs: list[tuple[str, str, bytes]] = []
    cumulative_raw_bytes = 0
    for up in files:
        undo_codes_in_name(up)
        orig_label = (up.filename or "upload.pdf").strip() or "upload.pdf"
        safe_fname = _SAFE_FILENAME_RE.sub("_", orig_label) or "upload.pdf"
        raw = await up.read(CODE_IMPORT.limit_for(orig_label) + 1)
        cumulative_raw_bytes += len(raw)
        if cumulative_raw_bytes > MAX_ZIP_UNCOMPRESSED_BYTES:
            raise HTTPException(status_code=413, detail="Uploaded files exceed maximum cumulative import size limit")
        uploaded_inputs.append((orig_label, safe_fname, raw))
    return uploaded_inputs


@router.post("/import-pdfs", response_model=CodePdfImportOut, response_model_exclude_unset=True)
async def import_code_pdfs(
    files: list[UploadFile] = File(...),
    commit: bool = Form(False),
    target_chapter_id: int | None = Form(None),
    overwrite_existing: bool = Form(True),
    split_children: bool = Form(True),
    enable_ocr: bool = Form(True),
    publish_immediately: bool = Form(True),
    override_tree_json: str | None = Form(None, max_length=2 * 1024 * 1024),
    override_tree: UploadFile | None = File(None),
    failing_pdfs_reason: str = Form("", max_length=500),
    user: dict = Depends(require_permission("codification.manage")),
):
    """Preview or commit uploaded PDFs. A reviewed tree goes in ``override_tree`` (a JSON file part, so it
    is not held to the 1 MB form-field limit) or, when small, in ``override_tree_json``. PDFs that fail the
    accessibility checks are attached only with ``failing_pdfs_reason``; without it, their text is imported alone."""
    require_not_demo_mode("Bulk PDF code import")
    _check_reason(failing_pdfs_reason)
    if not files:
        raise HTTPException(status_code=400, detail="Please upload at least one PDF or .zip file")
    if len(files) > MAX_IMPORT_FILES:
        raise HTTPException(status_code=400, detail=f"Cannot import more than {MAX_IMPORT_FILES} files per request")
    if commit:
        ask_to_import(overwrite=overwrite_existing, publish=publish_immediately)

    uploaded_inputs = await _read_uploads(files)
    tree_json: str | bytes | None = override_tree_json
    if override_tree is not None:
        tree_json = await override_tree.read(MAX_OVERRIDE_TREE_BYTES + 1)
    if tree_json and len(tree_json) > MAX_OVERRIDE_TREE_BYTES:
        raise HTTPException(status_code=413, detail="The reviewed import tree exceeds the maximum size")

    def _process_import() -> dict:
        read = ReadDocuments(target=resolve_target_chapter(target_chapter_id))
        pdfs = unpacked_pdfs(uploaded_inputs, read.warnings)
        if commit and tree_json:
            use_reviewed_tree(read, pdfs, tree_json)
        else:
            read_files(read, pdfs, split_children, enable_ocr)
        if not commit:
            return preview(read)

        stats = new_stats(read.warnings)
        with source_pdfs(stats, read.pdf_by_ref, failing_pdfs_reason), pool.connection() as conn:
            commit_chapters_tree(
                conn, read.chapters, read.target, overwrite_existing, publish_immediately, user, stats, {}
            )
            record_audit(
                user["username"],
                "codification.import_pdfs",
                "code_chapters",
                target_chapter_id if target_chapter_id is not None else "all",
                f"Imported {counted(read.files_processed, 'PDF')}: created={stats['sections_created']}, updated={stats['sections_updated']}",
                conn=conn,
            )
        return _committed(read, stats)

    return await run_in_threadpool(_process_import)


class ImportTreeIn(BaseModel):
    chapters: list[dict] = Field(..., max_length=200)
    target_chapter_id: int | None = None
    overwrite_existing: bool = True
    publish_immediately: bool = True


@router.post("/import-tree", response_model=CodeTreeImportOut, response_model_exclude_unset=True)
def import_code_tree(
    body: ImportTreeIn,
    user: dict = Depends(require_permission("codification.manage")),
):
    require_not_demo_mode("Importing code tree")
    if not body.chapters:
        raise HTTPException(status_code=400, detail="No chapters supplied for import")
    target_chap_info = resolve_target_chapter(body.target_chapter_id)
    cleaned_chaps = chapters_with_sections(body.chapters)
    stats = new_stats([])
    with source_pdfs(stats, {}, ""), pool.connection() as conn:
        commit_chapters_tree(
            conn, cleaned_chaps, target_chap_info, body.overwrite_existing, body.publish_immediately, user, stats, {}
        )
        # Asked once it is known that nothing is refused. The question takes back what was saved.
        ask_to_import(overwrite=body.overwrite_existing, publish=body.publish_immediately)
        record_audit(
            user["username"],
            "codification.import_tree",
            "code_chapters",
            body.target_chapter_id if body.target_chapter_id is not None else "all",
            f"Imported code tree: created={stats['sections_created']}, updated={stats['sections_updated']}",
            conn=conn,
        )
    return {"mode": "committed", **public_stats(stats)}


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
    read = ReadDocuments(target=resolve_target_chapter(body.target_chapter_id))
    for item in body.items:
        url = (item.url or "").strip()
        if url:
            read_url(read, url, (item.title or item.link_text or "").strip(), body.split_children, body.enable_ocr)
    if not body.commit:
        return preview(read)

    stats = new_stats(read.warnings)
    with source_pdfs(stats, {}, ""), pool.connection() as conn:
        commit_chapters_tree(
            conn, read.chapters, read.target, body.overwrite_existing, body.publish_immediately, user, stats, {}
        )
        record_audit(
            user["username"],
            "codification.import_urls",
            "code_chapters",
            body.target_chapter_id if body.target_chapter_id is not None else "all",
            f"Imported {counted(read.files_processed, 'URL PDF')}: created={stats['sections_created']}, updated={stats['sections_updated']}",
            conn=conn,
        )
    return _committed(read, stats)


@router.post("/import-urls", response_model=CodeUrlImportOut, response_model_exclude_unset=True)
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
    if body.commit:
        ask_to_import(overwrite=body.overwrite_existing, publish=body.publish_immediately)
    return await run_in_threadpool(_import_urls_worker, body, user)
