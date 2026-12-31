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

"""Endpoints for notices of violation, files, messages and deleting a case.

The rules are in ``violation_notices``, ``documents``, ``messages`` and ``casework``.
"""
from fastapi import APIRouter, Depends, File, Form, Query, Request, Response, UploadFile
from fastapi.concurrency import run_in_threadpool

from ...pdf_accessibility.file_problems import stored_file_problems
from ...limits.public_limits import enforce_visitor_limit
from ...storage import COMPLAINT_FILE, read_upload, StoredFileResponse
from ...auth.config import require_not_demo_mode
from ...auth.sessions import current_user, require_permission
from . import casework, documents, messages, violation_notices
from .models import ComplaintDocumentPatch, ComplaintMessageIn, NoticeOfViolationIn
from ...answers import DeletedOut
from .staff_answers import StaffComplaintOut
from ...pdf.answers import FileProblemsOut

router = APIRouter()

# Files of up to 25 MB each, from one internet address in a day, which a library or city hall may share.
_MAX_FILES_PER_VISITOR = 60


@router.post("/{complaint_id}/nov", response_model=StaffComplaintOut, response_model_exclude_unset=True)
def issue_notice_of_violation(
    complaint_id: int,
    body: NoticeOfViolationIn,
    user: dict = Depends(require_permission("complaints.manage")),
):
    """Issue a Section 618.040 Notice of Violation (compliance deadline <= 60 days)."""
    # audit-exempt: issue_notice calls record_audit()
    return violation_notices.issue_notice(complaint_id, body, user)


@router.post("/{complaint_id}/documents", response_model=StaffComplaintOut, response_model_exclude_unset=True)
async def upload_complaint_document(
    complaint_id: int,
    request: Request,
    file: UploadFile = File(...),
    doc_category: str = Form("evidence", max_length=64),
    title: str = Form("", max_length=240),
    is_confidential: bool | None = Form(None),
    upload_token: str = Form("", max_length=256),
):
    require_not_demo_mode("Uploading complaint documents")
    user = current_user(request)
    sender = await run_in_threadpool(documents.check_sender, complaint_id, user, upload_token)
    if not sender.is_staff:
        await run_in_threadpool(enforce_visitor_limit, request, "complaint_files", _MAX_FILES_PER_VISITOR, 86400)
    raw = await read_upload(file, COMPLAINT_FILE)
    return await run_in_threadpool(
        documents.add_document, complaint_id, sender, raw,
        filename=file.filename, category=doc_category, title=title, is_confidential=is_confidential,
    )


@router.get("/documents/{doc_id}/download", response_class=Response)
def download_complaint_document(doc_id: int, request: Request, complaint_number: str = Query("", max_length=64)):
    stored, media_type, disposition, safe_name = documents.open_document(
        doc_id, current_user(request), complaint_number, request
    )
    return StoredFileResponse(
        stored,
        media_type=media_type,
        headers={
            "Content-Disposition": f'{disposition}; filename="{safe_name}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.get(
    "/documents/{doc_id}/accessibility",
    response_model=FileProblemsOut, response_model_exclude_unset=True,
)
def check_complaint_document(doc_id: int, user: dict = Depends(require_permission("complaints.manage"))):
    """What a screen reader would have trouble with. Staff are warned; no upload is refused for it."""
    doc = documents.stored_document(doc_id, user)
    return stored_file_problems(doc["object_key"], doc["filename"])


@router.patch("/{complaint_id}/documents/{doc_id}", response_model=StaffComplaintOut, response_model_exclude_unset=True)
def update_complaint_document(
    complaint_id: int,
    doc_id: int,
    body: ComplaintDocumentPatch,
    user: dict = Depends(require_permission("complaints.manage")),
):
    """Make a document public or confidential; either decision completes its review."""
    # audit-exempt: set_visibility calls record_audit()
    require_not_demo_mode("Changing complaint documents")
    return documents.set_visibility(complaint_id, doc_id, body.is_confidential, user)


@router.delete(
    "/{complaint_id}/documents/{doc_id}", dependencies=[Depends(require_permission("complaints.delete"))],
    response_model=StaffComplaintOut, response_model_exclude_unset=True,
)
def delete_complaint_document(
    complaint_id: int,
    doc_id: int,
    user: dict = Depends(require_permission("complaints.manage")),
):
    # audit-exempt: delete_document calls record_audit()
    require_not_demo_mode("Deleting complaint documents")
    return documents.delete_document(complaint_id, doc_id, user)


@router.post(
    "/{complaint_id}/messages", status_code=201, response_model=StaffComplaintOut, response_model_exclude_unset=True,
)
def post_complaint_message(
    complaint_id: int,
    body: ComplaintMessageIn,
    user: dict = Depends(require_permission("complaints.submit", "complaints.manage")),
):
    """Post a two-way message on a complaint (or internal staff note)."""
    # audit-exempt: logged in complaint_activity_log
    return messages.post_message(complaint_id, body, user)


@router.delete(
    "/{complaint_id}", dependencies=[Depends(require_permission("complaints.delete"))],
    response_model=DeletedOut, response_model_exclude_unset=True,
)
def delete_complaint(complaint_id: int, user: dict = Depends(require_permission("complaints.manage"))):
    require_not_demo_mode("Deleting complaints")
    # audit-exempt: delete_case calls record_audit()
    casework.delete_case(complaint_id, user)
    return {"deleted": True, "id": complaint_id}
