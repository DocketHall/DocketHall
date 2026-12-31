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

"""Files on a case: who may add, open, release or delete one."""
from __future__ import annotations

import hashlib
import hmac
import io
import os
import secrets
from collections.abc import Callable
from typing import NamedTuple

from fastapi import HTTPException, Request

from ...text.stand_ins import ANONYMOUS, PUBLIC, RESIDENT
from ...registry.file_use import remove_unused_files
from ...env import constant_time_equal
from ...saving.ask_first import ask_first
from ...saving.ask_first import ask_to_delete
from ...audit import record_audit
from ...auth.roles import has_permission
from ...auth.sessions import in_person
from ...db import pool
from ...storage.document_privacy import PICTURES, without_private_details
from ...pdf_accessibility.file_problems import file_problems, stored_file_problems
from ...registry import is_public_card_enabled
from ...db.rows import Conn, Row, require_row
from ...values.field_errors import field_error
from ...storage import (
    COMPLAINT_EVIDENCE,
    COMPLAINT_FILE,
    StoredFile,
    document_bucket,
    document_storage,
    open_stored_file,
    safe_inline_media_type,
    staged_object,
    validate_document_upload,
)
from ...tenancy import tenant_object_key
from . import queries
from .answers import FiledComplaintOut, PublicComplaintOut
from .case_view import (
    adds_files_as, fetch_activity, fetch_docs, follows_own_cases, load_staff_case, may_handle_file, serialize_private,
    serialize_public,
)
from .filing import hash_upload_token
from .numbers import CASE_NUMBERS
from .schema import _SAFE_FILENAME_RE, VALID_DOC_CATEGORIES
from ...text.words import in_sentence

MAX_PUBLIC_COMPLAINT_DOCS = 10
_NEEDS_PRIVATE = "Confidential document requires complaints.view_private"


class Sender(NamedTuple):
    """Who is adding a file. A filer holds the token issued on filing."""

    user: dict | None
    is_staff: bool
    is_owner: bool
    is_filer: bool

    @property
    def needs_review(self) -> bool:
        """What residents attach stays off the public log until staff review it."""
        return not self.is_staff or self.is_owner or self.is_filer

    @property
    def shown_name(self) -> str:
        if self.user and (self.is_staff or self.is_owner):
            return self.user["username"]
        # Someone who filed signed out and has since signed in still filed anonymously.
        return RESIDENT if self.user else PUBLIC


def safe_filename(name: str | None) -> str:
    return _SAFE_FILENAME_RE.sub("_", name or "attachment").strip("._") or "attachment"


def _check_room(conn: Conn, complaint_id: int, sender: Sender) -> None:
    if not sender.is_staff and queries.count_documents(conn, complaint_id) >= MAX_PUBLIC_COMPLAINT_DOCS:
        raise HTTPException(
            status_code=429,
            detail=f"Maximum of {MAX_PUBLIC_COMPLAINT_DOCS} public attachments per complaint reached",
        )


def check_sender(complaint_id: int, user: dict | None, upload_token: str) -> Sender:
    """Refuse a file before it is read, if this person may not add one."""
    with pool.connection() as conn:
        case = queries.upload_rights(conn, complaint_id)
        if not case:
            raise HTTPException(status_code=404, detail="Complaint not found")
        token_hash, token = (case["upload_token_hash"] or "").strip(), upload_token.strip()
        sender = Sender(
            user,
            is_staff=bool(user and has_permission(user, "complaints.manage")),
            is_owner=bool((person := in_person(user)) and case["complainant_user_id"] is not None and person["id"] == case["complainant_user_id"]),
            is_filer=bool(token_hash and token and hmac.compare_digest(hash_upload_token(token), token_hash)),
        )
        # Only a complaint filed signed out has a token, though it may since have been given to an account.
        just_filed = case["is_recent"] and sender.is_filer
        if not (sender.is_staff or sender.is_owner or just_filed):
            raise HTTPException(status_code=403, detail="Not authorized to upload documents to this complaint")
        _check_room(conn, complaint_id, sender)
    return sender


def _as_others_see_it(row: Row, docs: list[dict], activity: list[dict], is_owner: bool) -> dict:
    """The case for someone who is not staff. Staff get the whole case from the upload route too, so it
    has no response model and what others get is filtered here."""
    model: type[PublicComplaintOut] = PublicComplaintOut
    out = serialize_public(row, docs=docs, activity=activity)
    if is_owner:
        model = FiledComplaintOut
        out = serialize_private(row, docs=docs, activity=activity, include_internal=False, include_complainant_private=True)
    return model.model_validate(out).model_dump(exclude_unset=True)


def _case_for(conn: Conn, complaint_id: int, sender: Sender) -> dict:
    user, is_owner = sender.user, sender.is_owner
    private = bool(user and has_permission(user, "complaints.view_private"))
    if user and sender.is_staff:
        return load_staff_case(conn, complaint_id, user)
    row = require_row(queries.case_row(conn, complaint_id))
    docs = fetch_docs(
        conn, complaint_id, include_confidential=private, include_pending=private or is_owner,
        own_uploader=adds_files_as(user) if user and is_owner else "",
    )
    activity = fetch_activity(
        conn, complaint_id, include_internal=False, include_complainant_private=(private or is_owner),
        complainant_username=row["complainant_username"] or "",
    )
    return _as_others_see_it(row, docs, activity, is_owner)


def _ask_to_publish(filename: str, problems: Callable[[], list[str]]) -> None:
    """The one question before a file on a case becomes public, on upload or later. `problems` says who could not read it."""
    try:
        found = problems()
    except HTTPException:
        found = ["It could not be checked."]
    ask_first(
        "publish-file", f"Show {filename} in the public Complaint Log Book?", button="Make Public", danger=True,
        because=[
            "Anyone will be able to download it. Check first that it does not identify the complainant.",
            f"Accessibility warning: {' '.join(found)}" if found else "",
        ],
    )


def _record(complaint_id: int, sender: Sender, document: dict) -> dict:
    """Save the document's row and history, unless the case is gone or has filled up meanwhile."""
    name, category, is_confidential = document["filename"], document["doc_category"], document["is_confidential"]
    with pool.connection() as conn, conn.transaction():
        if queries.lock_case_number(conn, complaint_id) is None:
            raise HTTPException(status_code=404, detail="Complaint not found")
        # Files sent at the same moment all passed the first check.
        _check_room(conn, complaint_id, sender)
        uploader = ANONYMOUS if sender.is_filer and queries.is_anonymous(conn, complaint_id) else sender.shown_name
        queries.insert_document(conn, {
            **document, "complaint_id": complaint_id, "pending_review": sender.needs_review, "uploaded_by": uploader,
        })
        queries.touch_case(conn, complaint_id)
        queries.add_activity(
            conn, complaint_id, "document_uploaded", uploader, f"Uploaded {in_sentence('complaint_document', category)}: {name}",
            is_internal=is_confidential or sender.needs_review,
        )
        record_audit(
            uploader,
            "complaints.document_uploaded",
            "complaints",
            str(complaint_id),
            f"Uploaded {in_sentence('complaint_document', category)} '{name}' (confidential={is_confidential})",
            conn=conn,
        )
        return _case_for(conn, complaint_id, sender)


def add_document(
    complaint_id: int, sender: Sender, raw: bytes, *, filename: str | None, category: str, title: str, is_confidential: bool | None
) -> dict:
    """Store the file and record it. Returns the case as the sender may see it.

    A file staff add is confidential unless they say otherwise. What a resident adds waits for review.
    """
    if is_confidential is None:
        is_confidential = not sender.needs_review
    category = category.strip().lower()
    name = safe_filename(os.path.basename(filename or "attachment"))
    kind = COMPLAINT_EVIDENCE if sender.needs_review else COMPLAINT_FILE
    content_type = validate_document_upload(name, raw, kind=kind)
    is_picture = os.path.splitext(name)[1].lower() in PICTURES
    # Staff also add what a resident handed them, as evidence. Their own notices keep their author and signature.
    if is_picture or sender.needs_review or category == "evidence":
        raw = without_private_details(name, raw)
        if len(raw) > kind.max_bytes:
            raise field_error(kind.too_large, "file", status_code=413)
    if not is_confidential and not sender.needs_review:
        _ask_to_publish(name, lambda: file_problems(name, lambda: raw))
    object_key = tenant_object_key(f"complaints/{complaint_id}/{secrets.token_hex(8)}_{name}")
    document = {
        "doc_category": category if category in VALID_DOC_CATEGORIES else "other",
        "is_confidential": is_confidential,
        "title": title.strip() or name,
        "filename": name,
        "content_type": content_type,
        "size_bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "object_key": object_key,
    }
    with staged_object(
        document_storage(), document_bucket(), object_key, io.BytesIO(raw), length=len(raw), content_type=content_type
    ):
        return _record(complaint_id, sender, document)


def _check_reader(doc: Row, user: dict | None, complaint_number: str, request: Request) -> None:
    """Refuse someone who may not open this file."""
    private = bool(user and has_permission(user, "complaints.view_private"))
    is_staff = bool(user and (private or has_permission(user, "complaints.manage")))
    is_owner = bool(user and follows_own_cases(user) and doc["complainant_user_id"] and user["id"] == doc["complainant_user_id"])
    if not (is_staff or is_owner):
        if not is_public_card_enabled("complaints"):
            raise HTTPException(status_code=404, detail='Public feature "complaints" is disabled')
        expected = (doc["complaint_number"] or "").upper()
        if not CASE_NUMBERS.find(complaint_number, request, lambda given: constant_time_equal(given, expected) or None):
            raise HTTPException(status_code=403, detail="Complaint number or authorization required")
        if doc["pending_review"]:
            raise HTTPException(status_code=404, detail="Document not found")
    waits_for_review_of_own_case = is_owner and doc["pending_review"] and not doc["is_confidential"]
    hidden = doc["is_confidential"] or doc["pending_review"]
    if hidden and not (waits_for_review_of_own_case or ((is_staff or is_owner) and user and may_handle_file(doc, user))):
        raise HTTPException(status_code=403, detail=_NEEDS_PRIVATE)


def _require_may_handle(doc: Row, user: dict) -> None:
    if not may_handle_file(doc, user):
        raise HTTPException(status_code=403, detail=_NEEDS_PRIVATE)


def open_document(doc_id: int, user: dict | None, complaint_number: str, request: Request) -> tuple[StoredFile, str, str, str]:
    """The file, its media type, how a browser may show it, and its name."""
    with pool.connection() as conn:
        doc = queries.document_to_download(conn, doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    _check_reader(doc, user, complaint_number, request)

    stored = open_stored_file(
        doc["object_key"], COMPLAINT_FILE.max_bytes,
        missing="Document file not found in storage", too_large="Stored document exceeds size limit",
    )
    media_type, disposition = safe_inline_media_type(stored.head, doc["content_type"])
    return stored, media_type, disposition, safe_filename(doc["filename"])


def stored_document(doc_id: int, user: dict) -> Row:
    """Where a file is kept and its name, for staff who may open it."""
    with pool.connection() as conn:
        doc = queries.document_to_download(conn, doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    _require_may_handle(doc, user)
    return doc


def _lock_document(conn: Conn, complaint_id: int, doc_id: int, user: dict) -> Row:
    doc = queries.lock_document(conn, complaint_id, doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    _require_may_handle(doc, user)
    return doc


def set_visibility(complaint_id: int, doc_id: int, is_confidential: bool, user: dict) -> dict:
    """Make a document public or confidential; either decision completes its review."""
    if not is_confidential:
        doc = stored_document(doc_id, user)
        if doc["is_confidential"] or doc["pending_review"]:
            _ask_to_publish(doc["filename"], lambda: stored_file_problems(doc["object_key"], doc["filename"])["problems"])
    with pool.connection() as conn, conn.transaction():
        doc = _lock_document(conn, complaint_id, doc_id, user)
        if doc["pending_review"] or doc["is_confidential"] != is_confidential:
            queries.review_document(conn, doc_id, is_confidential)
            record_audit(
                user["username"],
                "complaints.document_visibility",
                "complaints",
                str(complaint_id),
                f"Marked '{doc['filename']}' {'confidential' if is_confidential else 'public'}",
                conn=conn,
            )
        return load_staff_case(conn, complaint_id, user)


def delete_document(complaint_id: int, doc_id: int, user: dict) -> dict:
    with pool.connection() as conn, conn.transaction():
        doc = _lock_document(conn, complaint_id, doc_id, user)
        ask_to_delete(f"the file {doc['filename']}")
        queries.delete_document(conn, doc_id)
        record_audit(
            user["username"],
            "complaints.document_deleted",
            "complaints",
            str(complaint_id),
            f"Deleted document '{doc['filename']}'",
            conn=conn,
        )
        case = load_staff_case(conn, complaint_id, user)
    remove_unused_files([doc["object_key"]])
    return case
