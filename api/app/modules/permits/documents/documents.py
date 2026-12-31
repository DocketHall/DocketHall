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

"""One permit and the documents on it: upload, download, superseding and removal."""
import hashlib
import io
import re
import uuid
from dataclasses import dataclass
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.concurrency import run_in_threadpool

from ....text.stand_ins import same_person
from ....registry.file_use import remove_unused_files
from ....saving.ask_first import ask_to_delete
from ....audit import record_audit
from ....auth.config import require_not_demo_mode
from ....auth.roles import has_permission
from ....auth.sessions import require_permission
from ....db import pool
from ....env import settings as env_settings
from ....messages.mail import own_address, send_direct_email
from ....db.rows import Conn
from ....storage import (
    PERMIT_DOCUMENT,
    document_bucket,
    document_storage,
    read_upload,
    staged_object,
    validate_document_upload,
)
from ....tenancy import tenant_object_key
from ..activity import log_activity
from .. import queries
from . import permit_pdf
from ..parcels import surveys
from .file_downloads import send_private_file
from ..status.holds import what_is_left
from ..access import check_permit_access, basic_permit_for
from ..loading import get_permit_or_404
from ..notices import notify_permit_staff
from ..parcels.property_links import find_or_create_parcel_for_permit
from ..schema import FINISHED_PERMIT_STATUSES, PERMIT_DOC_CATEGORIES
from ..review.reviewers import as_built_approvers, reviewers
from ..links import staff_permit_link
from ....text.words import in_sentence
from ..staff_answers import NextStepsOut, PermitDetailOut

MAX_DOCS_PER_PERMIT = env_settings.max_docs_per_permit
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
_CATEGORY_WORDS = (
    ("survey", "Land Survey / Photos"), ("plan", "Design Plans"), ("insurance", "Certificate of Insurance"), ("photo", "Inspection Photo"),
)

router = APIRouter()


def _name_of(title: str, filename: str) -> str:
    """The title starts out as the file's name, which is then said once."""
    return filename if title in ("", filename) else f"{title} ({filename})"


@router.get("/{permit_id}", response_model=PermitDetailOut, response_model_exclude_unset=True)
def get_permit(
    permit_id: int,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    with pool.connection() as conn:
        permit = get_permit_or_404(conn, permit_id, include_internal=has_permission(user, "permits.manage"))
    check_permit_access(permit, user)
    return permit


@router.get("/{permit_id}/next", response_model=NextStepsOut, response_model_exclude_unset=True)
def get_what_is_left(permit_id: int, _: dict = Depends(require_permission("permits.manage"))):
    """What stands before the permit's next status, all at once."""
    with pool.connection() as conn:
        return what_is_left(conn, get_permit_or_404(conn, permit_id))


def document_category(given: str) -> str:
    """The city's name for the kind of document. Other systems send names of their own, such as "site_plan"."""
    text = " ".join(given.replace("_", " ").split()).lower()
    exact = next((c for c in PERMIT_DOC_CATEGORIES if c.lower() == text), None)
    if exact:
        return exact
    if text in ("as built", "as-built drawing", "as built drawing"):
        return "As-Built"
    return next((c for word, c in _CATEGORY_WORDS if word in text), "Other")


def _checklist_name(conn: Conn, use_id: int | None, given: str) -> str:
    """The checklist entry a file answers, spelled as the city lists it, or "" when it answers none."""
    wanted = " ".join(given.split()).lower()
    if not wanted:
        return ""
    listed = conn.execute(
        "SELECT e->>'name' AS name FROM permit_uses u, jsonb_array_elements(u.extra_documents) e "
        "WHERE u.id = %s AND lower(e->>'name') = %s",
        (use_id, wanted),
    ).fetchone()
    if not listed:
        raise HTTPException(status_code=400, detail="That document is no longer on this permit's checklist")
    return listed["name"]


def _check_upload_allowed(conn: Conn, permit: dict, user: dict, inspection_id: int | None) -> None:
    """Refuse an upload to a finished permit, to a full one, or for an inspection of another one."""
    permit_id = permit["id"]
    if not has_permission(user, "permits.manage") and permit["status"] in FINISHED_PERMIT_STATUSES:
        raise HTTPException(
            status_code=400,
            detail=f"Documents cannot be uploaded to a {in_sentence('permit_status', permit['status'])} permit",
        )
    doc_count_row = conn.execute(
        "SELECT COUNT(*) FROM permit_documents WHERE permit_id = %s",
        (permit_id,),
    ).fetchone()
    doc_count = doc_count_row[0] if doc_count_row else 0
    if isinstance(doc_count, int) and doc_count >= MAX_DOCS_PER_PERMIT:
        raise HTTPException(
            status_code=429,
            detail=f"Maximum number of documents per permit reached ({MAX_DOCS_PER_PERMIT})",
        )
    if inspection_id is not None:
        insp_ok = conn.execute(
            "SELECT 1 FROM permit_inspections WHERE id = %s AND permit_id = %s",
            (inspection_id, permit_id),
        ).fetchone()
        if not insp_ok:
            raise HTTPException(status_code=400, detail="Selected inspection does not belong to this permit")


@dataclass(frozen=True)
class _Upload:
    """One file that passed its checks, on its way onto a permit."""

    permit_id: int
    category: str
    title: str
    filename: str
    content_type: str
    size: int
    sha256: str
    object_key: str
    inspection_id: int | None
    revision_round: int

    @property
    def is_as_built(self) -> bool:
        return self.category.strip().lower() in ("as-built", "as_built", "as-built drawing")


def _record_document(conn: Conn, doc: _Upload, item_name: str, username: str) -> None:
    """The document and its line in the permit's history."""
    conn.execute(
        "INSERT INTO permit_documents "
        "(permit_id, doc_category, title, filename, content_type, size_bytes, sha256, object_key, uploaded_by, inspection_id, revision_round, checklist_item) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (doc.permit_id, doc.category, doc.title, doc.filename, doc.content_type, doc.size, doc.sha256, doc.object_key, username, doc.inspection_id, max(1, doc.revision_round), item_name),
    )
    conn.execute("UPDATE permits SET updated_at = now() WHERE id = %s", (doc.permit_id,))
    log_activity(conn, doc.permit_id, "Document Uploaded", username, f"{doc.category}: {doc.filename}")


def _file_uploaded_survey(conn: Conn, permit: dict, doc: _Upload, user: dict) -> None:
    """Put a survey or as-built drawing on the parcel's record as well."""
    is_mgr = has_permission(user, "permits.manage")
    is_survey_doc = ("survey" in doc.category.strip().lower()) or doc.is_as_built
    can_promote_survey = is_mgr or (
        permit.get("status") in ("approved", "issued", "closed") and permit.get("parcel_verified")
    )
    if not (is_survey_doc and can_promote_survey):
        return
    prop_id = find_or_create_parcel_for_permit(conn, permit, allow_create=has_permission(user, "permits.manage"))
    if prop_id is None:
        return
    s_type = "as_built" if doc.is_as_built else "boundary"
    conn.execute(
        "INSERT INTO property_surveys "
        "(property_id, permit_id, survey_type, surveyor_name, filename, content_type, size_bytes, object_key, notes, uploaded_by) "
        "VALUES (%s, %s, %s, '', %s, %s, %s, %s, %s, %s)",
        (prop_id, doc.permit_id, s_type, doc.filename, doc.content_type, doc.size, doc.object_key, doc.title, user["username"]),
    )


def _submit_as_built(conn: Conn, permit: dict, doc: _Upload, username: str) -> list[str]:
    """Put an awaited as-built drawing up for review. Returns the addresses of those who review it."""
    if not (
        doc.is_as_built
        and permit.get("requires_as_built")
        and (permit.get("as_built_status") or "") in ("pending_submission", "revision_requested")
    ):
        return []
    conn.execute(
        "UPDATE permits SET as_built_status = 'under_review', updated_at = now() WHERE id = %s",
        (doc.permit_id,),
    )
    log_activity(
        conn, doc.permit_id, "As-Built Submitted", username, f"As-built drawing uploaded ({doc.filename}); awaiting review.",
    )
    return [u["email"] for u in as_built_approvers(reviewers(conn), permit["as_built_approver_role"]) if u["email"]]


def _announce_upload(conn: Conn, updated: dict, doc: _Upload, approver_emails: list[str], user: dict, request: Request) -> None:
    if updated["status"] == "draft":
        return  # the city has not received a draft yet; the message about the application lists its documents
    own = own_address(conn, user["username"]).lower()
    approvers = [address for address in approver_emails if address.lower() != own]
    if approvers:
        send_direct_email(
            approvers,
            f"As-Built Drawing Submitted — Permit {updated['permit_number']}",
            f"An As-Built drawing ({doc.filename}) was uploaded for permit {updated['permit_number']} ({updated['property_address']}) and is ready for review.",
            link_path=f"/app{staff_permit_link(doc.permit_id)}",
            conn=conn,
        )
    notify_permit_staff(
        "permits_documents",
        updated,
        "Document Uploaded",
        f"Category: {doc.category}\nFile: {_name_of(doc.title, doc.filename)}, Round {max(1, doc.revision_round)}",
        user["username"],
        request=request,
        conn=conn,
        told=tuple(approvers),
    )


@router.post(
    "/{permit_id}/documents", status_code=201, response_model=PermitDetailOut, response_model_exclude_unset=True,
)
async def upload_permit_document(
    permit_id: int,
    request: Request,
    file: UploadFile = File(...),
    doc_category: str = Form("Other", max_length=120),
    title: str = Form("", max_length=300),
    inspection_id: int | None = Form(None),
    revision_round: int = Form(1),
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
    # Last, and Annotated, so that code calling this directly need not name it.
    checklist_item: Annotated[str, Form(max_length=120)] = "",
):
    require_not_demo_mode("Uploading permit documents")
    def _preflight_permit() -> dict:
        with pool.connection() as conn:
            permit = get_permit_or_404(conn, permit_id)
            check_permit_access(permit, user)
            _check_upload_allowed(conn, permit, user, inspection_id)
            return permit

    await run_in_threadpool(_preflight_permit)

    raw = await read_upload(file, PERMIT_DOCUMENT)
    def _store_permit_doc() -> dict:
        orig_name = (file.filename or "document").strip() or "document"
        safe_name = _SAFE_FILENAME_RE.sub("_", orig_name).strip("._") or "document"
        ctype = validate_document_upload(safe_name, raw, kind=PERMIT_DOCUMENT)
        obj_key = tenant_object_key(f"permits/{permit_id}/{uuid.uuid4().hex[:12]}_{safe_name}")
        sha = hashlib.sha256(raw).hexdigest()
        clean_title = title.strip() or orig_name
        clean_cat = document_category(doc_category)
        doc = _Upload(permit_id, clean_cat, clean_title, orig_name, ctype, len(raw), sha, obj_key, inspection_id, revision_round)

        with (
            staged_object(
                document_storage(),
                document_bucket(),
                obj_key,
                io.BytesIO(raw),
                length=len(raw),
                content_type=ctype,
            ),
            pool.connection() as conn,
            conn.transaction(),
        ):
            conn.execute(
                "SELECT id, status, as_built_status FROM permits WHERE id = %s FOR UPDATE",
                (permit_id,),
            )
            permit = get_permit_or_404(conn, permit_id, include_internal=has_permission(user, "permits.manage"))
            _check_upload_allowed(conn, permit, user, inspection_id)
            item_name = _checklist_name(conn, permit.get("permit_use_id"), checklist_item)
            _record_document(conn, doc, item_name, user["username"])
            record_audit(
                user["username"],
                "permits.document_uploaded",
                "permits",
                str(permit_id),
                f"Uploaded {clean_cat}: {orig_name}",
                conn=conn,
            )
            _file_uploaded_survey(conn, permit, doc, user)
            approver_emails = _submit_as_built(conn, permit, doc, user["username"])
            updated = get_permit_or_404(conn, permit_id, include_internal=has_permission(user, "permits.manage"))
            _announce_upload(conn, updated, doc, approver_emails, user, request)
        return updated

    return await run_in_threadpool(_store_permit_doc)


# The survey routes keep their place between the upload and the download.
router.include_router(surveys.router)


@router.get("/{permit_id}/documents/{doc_id}/download", response_class=Response)
def download_permit_document(
    permit_id: int,
    doc_id: int,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    with pool.connection() as conn:
        basic_permit_for(conn, permit_id, user)
        row = queries.permit_document(conn, permit_id, doc_id)
        if not row:
            raise HTTPException(status_code=404, detail="Document not found")

    return send_private_file(
        row["object_key"], row["filename"], row["content_type"], unnamed="document", missing="Document file not found in storage",
    )


@router.patch(
    "/{permit_id}/documents/{doc_id}/supersede", response_model=PermitDetailOut, response_model_exclude_unset=True,
)
def toggle_supersede_document(
    permit_id: int,
    doc_id: int,
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    require_not_demo_mode("Toggling permit document superseded status")
    with pool.connection() as conn, conn.transaction():
        row = conn.execute(
            "UPDATE permit_documents SET is_superseded = NOT is_superseded "
            "WHERE id = %s AND permit_id = %s RETURNING id, title, filename, is_superseded",
            (doc_id, permit_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Document not found")
        updated = get_permit_or_404(conn, permit_id, include_internal=True)
        record_audit(
            user["username"],
            "permits.document_supersede_toggled",
            "permit_documents",
            str(doc_id),
            f"{'Superseded' if row['is_superseded'] else 'Restored'} {_name_of(row['title'], row['filename'])} on permit #{permit_id}",
            conn=conn,
        )
        state_label = "Marked Superseded" if row["is_superseded"] else "Restored from Superseded"
        notify_permit_staff(
            "permits_documents",
            updated,
            f"Document {state_label}",
            f"File: {_name_of(row['title'], row['filename'])}",
            user["username"],
            request=request,
            conn=conn,
        )
    return updated


@router.delete("/{permit_id}/documents/{doc_id}", response_model=PermitDetailOut, response_model_exclude_unset=True)
def delete_permit_document(
    permit_id: int,
    doc_id: int,
    request: Request,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    require_not_demo_mode("Deleting permit documents")
    object_key_to_remove = ""
    with pool.connection() as conn, conn.transaction():
        locked_row = conn.execute(
            "SELECT status, as_built_status FROM permits WHERE id = %s FOR UPDATE",
            (permit_id,),
        ).fetchone()
        if not locked_row:
            raise HTTPException(status_code=404, detail="Permit not found")
        permit = basic_permit_for(conn, permit_id, user)
        is_mgr = has_permission(user, "permits.manage")
        if not is_mgr and locked_row["status"] not in ("draft", "submitted", "needs_info"):
            raise HTTPException(status_code=400, detail="Documents cannot be removed after review approval")
        if not is_mgr:
            doc_owner = conn.execute(
                "SELECT uploaded_by FROM permit_documents WHERE id = %s AND permit_id = %s",
                (doc_id, permit_id),
            ).fetchone()
            if not doc_owner:
                raise HTTPException(status_code=404, detail="Document not found")
            if not same_person(doc_owner["uploaded_by"], user["username"]):
                raise HTTPException(status_code=403, detail="You can only remove documents that you uploaded")
        row = conn.execute(
            "DELETE FROM permit_documents WHERE id = %s AND permit_id = %s "
            "RETURNING object_key, doc_category, title, filename",
            (doc_id, permit_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Document not found")
        ask_to_delete(f"the document {row['title']} from permit {permit['permit_number']}")  # a no, or no answer yet, takes the delete back
        object_key_to_remove = row["object_key"] or ""
        conn.execute(
            "DELETE FROM property_surveys WHERE permit_id = %s AND object_key = %s",
            (permit_id, object_key_to_remove),
        )
        conn.execute("UPDATE permits SET updated_at = now() WHERE id = %s", (permit_id,))
        log_activity(conn, permit_id, "Document Removed", user["username"], f"{row['doc_category']}: {_name_of(row['title'], row['filename'])}")
        record_audit(
            user["username"],
            "permits.document_deleted",
            "permits",
            permit_id,
            f"Deleted {row['doc_category']}: {_name_of(row['title'], row['filename'])}",
            conn=conn,
        )
        updated = get_permit_or_404(conn, permit_id, include_internal=is_mgr)
        if updated["status"] != "draft":  # the city has not received a draft yet
            notify_permit_staff(
                "permits_documents",
                updated,
                "Document Removed",
                f"Category: {row['doc_category']}\nFile: {_name_of(row['title'], row['filename'])}",
                user["username"],
                request=request,
                conn=conn,
            )
    remove_unused_files([object_key_to_remove])
    return updated


router.include_router(permit_pdf.router)
