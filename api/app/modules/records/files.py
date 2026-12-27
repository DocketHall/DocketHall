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

"""The files of records and the answers to records requests: storing, sending, checking and removing them."""
import hashlib
import io
import re
import uuid

from fastapi import HTTPException
from fastapi.responses import RedirectResponse, Response

from ... import tenancy
from ...file_use import remove_unused_files
from ...ask_first import ask_first, ask_to_delete, ask_to_replace
from ...audit import record_audit
from ...db import pool
from ...env import settings as env_settings
from ...pdf import check as pdf_check
from ...pdf.check import _TENANT_CHECK_LIMITER, check_office_compliance, check_pdf_compliance
from ...pdf_accessibility import companions as pdf_companions, exemptions
from ...pdf_accessibility.file_problems import file_problems as problems_in, stored_file_problems
from ...rows import Row
from ...storage import (
    RECORD_FILE,
    StoredFileResponse,
    document_bucket,
    document_storage,
    get_object_or_404,
    open_stored_file,
    read_object_limited,
    safe_inline_media_type,
    staged_object,
    validate_document_upload,
)
from .queries import (
    delete_file_row,
    find_file,
    find_request,
    insert_record_file,
    lock_request,
    record_changed,
    save_request_file,
    share_lock_record,
)
from .documents import get_record_or_404, readable_file
from .requests import email_requester, request_answer

MAX_REPO_FILE_BYTES = env_settings.max_repo_file_bytes
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def _safe_name(filename: str, otherwise: str) -> str:
    return _SAFE_FILENAME_RE.sub("_", filename or otherwise).strip("._") or otherwise


def _read(object_key: str) -> bytes:
    obj = get_object_or_404(document_bucket(), object_key, detail="File not found")
    try:
        return read_object_limited(obj, MAX_REPO_FILE_BYTES, detail="File exceeds size limit")
    finally:
        obj.close()
        obj.release_conn()


def _file_or_404(file_id: int) -> Row:
    with pool.connection() as conn:
        row = find_file(conn, file_id)
    if not row:
        raise HTTPException(status_code=404, detail="File not found")
    return row


def _send_file(row: Row, cache_control: str) -> Response:
    stored = open_stored_file(
        row["object_key"], MAX_REPO_FILE_BYTES, missing="File not found", too_large="File exceeds size limit"
    )
    media_type, disp = safe_inline_media_type(stored.head, row["content_type"])
    return StoredFileResponse(
        stored,
        media_type=media_type,
        headers={
            "Content-Disposition": f'{disp}; filename="{_safe_name(row["filename"], "document")}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": cache_control,
        },
    )


def send_public_file(file_id: int) -> Response:
    with pool.connection() as conn:
        row = readable_file(conn, file_id, include_internal=False)
        if not row:
            raise HTTPException(status_code=404, detail="File not found")
        page = exemptions.archive_entry(conn, "record", file_id) or pdf_companions.web_only_url(conn, "record", file_id)
    if page:
        # Archived, or retired in favour of a web page; staff still have the PDF, and it is given on request
        return RedirectResponse(page, status_code=303, headers={"Cache-Control": "no-store"})
    return _send_file(row, "public, max-age=300")


def send_staff_file(file_id: int) -> Response:
    return _send_file(_file_or_404(file_id), "private, no-store")


def check_file(file_id: int) -> dict:
    """What a screen reader would have trouble with in this file. Only a few checks run at once."""
    row = _file_or_404(file_id)
    tenant_slug = tenancy.get_current_tenant_slug() or "default"
    if not _TENANT_CHECK_LIMITER.acquire(tenant_slug):
        raise HTTPException(status_code=429, detail="Too many concurrent PDF compliance checks for this organization. Please retry shortly.")
    try:
        if not pdf_check._PDF_CHECK_SEMAPHORE.acquire(blocking=False):
            raise HTTPException(status_code=503, detail="PDF compliance checker is busy. Please retry shortly.")
        try:
            data = _read(row["object_key"])
            name = row["filename"] or f"file_{file_id}.pdf"
            if name.lower().endswith((".docx", ".xlsx", ".pptx")):
                return check_office_compliance(data, name)
            return check_pdf_compliance(data, name)
        finally:
            pdf_check._PDF_CHECK_SEMAPHORE.release()
    finally:
        _TENANT_CHECK_LIMITER.release(tenant_slug)


def file_problems(file_id: int) -> dict[str, list[str]]:
    """What is wrong with this file, in plain words, for the warning beside it."""
    row = _file_or_404(file_id)
    return stored_file_problems(row["object_key"], row["filename"])


def check_record_exists(doc_id: int) -> None:
    with pool.connection() as conn:
        get_record_or_404(conn, doc_id)


def _save_file(doc_id: int, values: dict, check: dict | None, user: dict) -> dict:
    with pool.connection() as conn, conn.transaction():
        if not share_lock_record(conn, doc_id):
            raise HTTPException(status_code=404, detail="Repository record not found")
        file_id = insert_record_file(conn, {"document_id": doc_id, **values, "uploaded_by": user["username"]})
        pdf_companions.record_override(conn, user, "record", file_id, check)
        record_changed(conn, doc_id)
        record_audit(user["username"], "records.file_uploaded", "repository_documents", doc_id, f"Uploaded file '{values['filename']}' to record #{doc_id}", conn=conn)
        return get_record_or_404(conn, doc_id)


def add_file(doc_id: int, filename: str | None, raw: bytes, *, title: str, user: dict) -> dict:
    """Add a file to a record. A PDF or office document must meet the city's accessibility rules, or have a reason not to."""
    orig_name = (filename or "document").strip() or "document"
    ctype = validate_document_upload(orig_name, raw, kind=RECORD_FILE)
    # A new file has no approval or exemption yet, so no file id is passed
    check: dict | None
    with pool.connection() as conn:
        if ctype == "application/pdf":
            check = pdf_companions.enforce_pdf_upload_policy(
                conn, user, "record", 0, raw, filename=orig_name, expected_title=title.strip(),
            )
        else:
            check = pdf_companions.enforce_document_upload_policy(conn, user, "record", 0, raw, filename=orig_name)
    obj_key = tenancy.tenant_object_key(f"records/{doc_id}/{uuid.uuid4().hex[:12]}_{_safe_name(orig_name, 'document')}")
    with staged_object(document_storage(), document_bucket(), obj_key, io.BytesIO(raw), length=len(raw), content_type=ctype):
        return _save_file(doc_id, {
            "title": title.strip() or orig_name,
            "filename": orig_name,
            "content_type": ctype,
            "size_bytes": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
            "object_key": obj_key,
        }, check, user)


def remove_file(doc_id: int, file_id: int, user: dict) -> dict:
    with pool.connection() as conn, conn.transaction():
        row = delete_file_row(conn, doc_id, file_id)
        if not row:
            raise HTTPException(status_code=404, detail="File not found")
        ask_to_delete(f"the file {row['filename']}")
        originals = pdf_companions.forget_originals(conn, "record", [file_id])
        record_audit(user["username"], "records.file_deleted", "repository_documents", doc_id, f"Deleted file '{row['filename']}' from record #{doc_id}", conn=conn)
        rec = get_record_or_404(conn, doc_id)
    remove_unused_files([row["object_key"]])
    remove_unused_files(originals)
    return rec


def _hard_to_read(filename: str, raw: bytes) -> list[str]:
    """What some people could not read in this file, for a question before it answers a request."""
    if filename.lower().endswith(".zip"):
        return ["DocketHall cannot check the files inside a ZIP file."]
    try:
        return problems_in(filename, lambda: raw)
    except HTTPException as exc:  # the checker is busy, which is no reason to keep the answer back
        return [f"The file could not be checked. {exc.detail}"]


def _ask_to_send(old: str, new: str, problems: list[str]) -> None:
    """One question before a file answers a request: about the file it replaces, or that some people cannot read it."""
    warning = f"Some people may not be able to read the new file: {' '.join(problems)}" if problems else ""
    ask_to_replace(old, new, because=f"The requester is not emailed about the new one. {warning}".strip())
    if problems and not old:
        ask_first("send_unreadable", f"Send {new} although some people may not be able to read it?", button="Send Anyway", because=problems)


def _replace_request_file(req_id: int, object_key: str, filename: str, problems: list[str]) -> tuple[Row, str, str]:
    """The changed request, where its earlier file is stored, and whether the requester was emailed."""
    with pool.connection() as conn, conn.transaction():
        locked = lock_request(conn, req_id)
        if not locked:
            raise HTTPException(status_code=404, detail="Records request not found")
        _ask_to_send(locked["fulfillment_filename"] if locked["fulfillment_object_key"] else "", filename, problems)
        row = save_request_file(conn, req_id, object_key, filename)
        # A first file for a request already answered is news too. A replacement is not.
        first_file = row["status"] in ("ready", "fulfilled") and not locked["fulfillment_object_key"]
        told = email_requester(row, conn=conn) if row["status"] != locked["status"] or first_file else ""
        return row, locked["fulfillment_object_key"], told


def store_request_file(req_id: int, filename: str | None, raw: bytes, user: dict) -> dict:
    """Keep the answer to a request in place of any earlier one. A request still open becomes ready, and the requester is told."""
    with pool.connection() as conn:
        if not find_request(conn, req_id):
            raise HTTPException(status_code=404, detail="Records request not found")
    orig_name = (filename or "fulfillment.pdf").strip() or "fulfillment.pdf"
    ctype = validate_document_upload(orig_name, raw, kind=RECORD_FILE)
    problems = _hard_to_read(orig_name, raw)
    obj_key = tenancy.tenant_object_key(f"foia/{req_id}/{uuid.uuid4().hex[:12]}_{_safe_name(orig_name, 'fulfillment')}")
    with staged_object(document_storage(), document_bucket(), obj_key, io.BytesIO(raw), length=len(raw), content_type=ctype):
        row, old_key, told = _replace_request_file(req_id, obj_key, orig_name, problems)
    if old_key and old_key != obj_key:
        remove_unused_files([old_key])
    record_audit(user["username"], "records.foia_upload", "public_records_requests", row["id"], f"{row['request_number']}: {orig_name}")
    return {**request_answer(row), "told": told}


def send_request_file(row: Row | None) -> Response:
    if not row or not row["fulfillment_object_key"]:
        raise HTTPException(status_code=404, detail="Fulfillment file not available")
    return StoredFileResponse(
        open_stored_file(
            row["fulfillment_object_key"], MAX_REPO_FILE_BYTES,
            missing="Fulfillment file not available", too_large="Fulfillment file exceeds size limit",
        ),
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="{_safe_name(row["fulfillment_filename"], "records")}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )
