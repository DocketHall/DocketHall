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

"""The file attached to a notice: storing it, and sending it to the public."""
import hashlib
import io
import os
import re
from typing import Any, NamedTuple
import uuid

from fastapi import HTTPException

from ....saving.ask_first import ask_to_replace
from . import queries
from .listings import shown_notice
from ....audit import record_audit
from ....registry.file_use import remove_unused_files
from ....db import pool
from ....storage.images import strip_image_metadata
from ....pdf.ua import is_placeholder_alt
from ....pdf_accessibility import companions as pdf_companions, exemptions
from ....pdf_accessibility.file_problems import stored_file_problems
from ....db.rows import require_row
from ....storage import (
    NOTICE_FILE, StoredFile, document_bucket, document_storage, open_stored_file, safe_inline_media_type,
    staged_object, validate_document_upload,
)
from ....tenancy import tenant_object_key

ALT_REQUIRED = "Add an image description for the attached picture before publishing this notice"
_PICTURE_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".gif")
_SAFE_FILE_RE = re.compile(r"[^A-Za-z0-9._-]+")


class PublicFile(NamedTuple):
    stored: StoredFile
    filename: str
    media_type: str
    disposition: str


def is_picture(filename: str | None) -> bool:
    return (filename or "").lower().endswith(_PICTURE_EXTS)


def uploaded_url(notice_id: int) -> str:
    return f"/api/notices/public/{notice_id}/attachment"


def _description(notice_id: int, alt_text, filename: str) -> str:
    """The description sent with an upload; a picture added to a live notice must have one."""
    description = alt_text.strip() if isinstance(alt_text, str) else ""  # direct callers get the Form default
    if is_picture(filename) and is_placeholder_alt(description):
        with pool.connection() as conn:
            row = queries.published_state(conn, notice_id)
        if row and row["is_published"]:
            raise HTTPException(status_code=400, detail=ALT_REQUIRED)
    return description


def _without_metadata(raw: bytes, filename: str) -> bytes:
    if not is_picture(filename):
        return raw
    try:
        return strip_image_metadata(raw, os.path.splitext(filename)[1], strict=True)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _enforce_accessibility_policy(notice_id: int, raw: bytes, filename: str, user: dict) -> dict[str, Any] | None:
    is_pdf = filename.lower().endswith(".pdf")
    enforce = pdf_companions.enforce_pdf_upload_policy if is_pdf else pdf_companions.enforce_document_upload_policy
    with pool.connection() as conn:
        return enforce(conn, user, "notice", notice_id, raw, filename=filename)


def store_attachment(notice_id: int, filename: str | None, raw: bytes, *, alt_text, user: dict) -> dict:
    """Put a file on a notice in place of any it had."""
    with pool.connection() as conn:
        if not queries.published_state(conn, notice_id):
            raise HTTPException(status_code=404, detail="Notice not found")
    name = _SAFE_FILE_RE.sub("_", os.path.basename(filename or "attachment.pdf")) or "attachment.pdf"
    media_type = validate_document_upload(name, raw, kind=NOTICE_FILE)
    description = _description(notice_id, alt_text, name)
    data = _without_metadata(raw, name)
    check = _enforce_accessibility_policy(notice_id, raw, name, user)
    key = tenant_object_key(f"notices/{notice_id}/{uuid.uuid4().hex[:12]}-{name}")
    changes = {
        "attachment_key": key, "attachment_filename": name, "attachment_url": uploaded_url(notice_id),
        "attachment_alt": description, "attachment_size_bytes": len(data),
    }
    with (
        staged_object(document_storage(), document_bucket(), key, io.BytesIO(data), length=len(data), content_type=media_type),
        pool.connection() as conn,
        conn.transaction(),
    ):
        locked = queries.lock_notice(conn, notice_id)
        if not locked:
            raise HTTPException(status_code=404, detail="Notice not found")
        old_key = locked["attachment_key"]
        ask_to_replace(locked["attachment_filename"] if old_key else "", name)
        row = require_row(queries.update_notice(conn, notice_id, changes))
        pdf_companions.mark_companion_stale_if_changed(conn, "notice", notice_id, hashlib.sha256(data).hexdigest())
        originals = pdf_companions.forget_originals(conn, "notice", [notice_id])
        pdf_companions.record_override(conn, user, "notice", notice_id, check)
        record_audit(user["username"], "notice.attachment", "city_notices", notice_id, f"Uploaded {name} to notice #{notice_id}", conn=conn)
    remove_unused_files(originals)
    if old_key and old_key != key:
        remove_unused_files([old_key])
    return shown_notice(row)


def attachment_problems(notice_id: int) -> dict[str, list[str]]:
    """What is wrong with a notice's file, in plain words, for the warning staff see."""
    with pool.connection() as conn:
        row = queries.stored_attachment(conn, notice_id)
    if not row or not row["attachment_key"]:
        raise HTTPException(status_code=404, detail="Attachment not found")
    return stored_file_problems(row["attachment_key"], row["attachment_filename"] or "")


def public_file(notice_id: int) -> PublicFile | str:
    """The file on a notice the public can see, or the address of its web version when that is all the city offers."""
    with pool.connection() as conn:
        row = queries.public_attachment(conn, notice_id)
    if not row or not row["attachment_key"]:
        raise HTTPException(status_code=404, detail="Attachment not found")
    with pool.connection() as conn:
        page = exemptions.archive_entry(conn, "notice", notice_id) or pdf_companions.web_only_url(conn, "notice", notice_id)
    if page:
        return page
    stored = open_stored_file(
        row["attachment_key"], NOTICE_FILE.max_bytes,
        missing="Attachment file not found in storage", too_large="Attachment exceeds size limit",
    )
    unnamed = f"notice-{notice_id}.pdf"
    filename = _SAFE_FILE_RE.sub("_", os.path.basename(row["attachment_filename"] or unnamed)).strip("._") or unnamed
    is_pdf = filename.lower().endswith(".pdf")
    media_type, disposition = safe_inline_media_type(stored.head, "application/pdf" if is_pdf else "application/octet-stream")
    return PublicFile(stored, filename, media_type, disposition)
