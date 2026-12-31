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

"""Notice endpoints: the public list, responses to postings, and the staff screens.

Each checks the request and the permission. The rules are in ``listings``, ``editing``, ``publishing``, ``attachments``
and ``responses``, and the SQL in ``queries``.
"""
from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import RedirectResponse, Response

from . import attachments, listings, responses
from .editing import add_notice, edit_notice, remove_notice
from .models import NoticeIn, NoticePatch, NoticeResponseIn
from ....answers.paging import Search
from ....auth.config import require_not_demo_mode
from ....auth.sessions import require_permission
from .answers import NoticeResponseReceiptOut, PublicNoticeOut
from ....registry import require_public_card_enabled
from ....storage import NOTICE_FILE, read_upload, StoredFileResponse
from ....answers import DeletedOut
from .staff_answers import StaffNoticeOut, NoticeResponsePageOut
from ....pdf.answers import FileProblemsOut

router = APIRouter(prefix="/api/notices", tags=["notices"])


@router.get(
    "/public", dependencies=[Depends(require_public_card_enabled("notices"))],
    response_model=list[PublicNoticeOut],
    response_model_exclude_unset=True,
)
def list_public_notices(
    response: Response,
    category: str | None = Query(None, max_length=64),
    q: Search = "",
    limit: int = Query(100, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    return listings.page_of(response, category, q.strip(), limit, offset, public_only=True)


@router.get("", response_model=list[StaffNoticeOut], response_model_exclude_unset=True)
def list_all_notices(
    response: Response,
    category: str | None = Query(None, max_length=64),
    q: Search = "",
    limit: int = Query(200, ge=1, le=200),
    offset: int = Query(0, ge=0),
    _: dict = Depends(require_permission("notices.manage")),
):
    return listings.page_of(response, category, q.strip(), limit, offset, public_only=False)


@router.post("", status_code=201, response_model=StaffNoticeOut, response_model_exclude_unset=True)
def create_notice(
    body: NoticeIn,
    user: dict = Depends(require_permission("notices.manage")),
):
    # audit-exempt: add_notice calls record_audit()
    return add_notice(body, user)


@router.patch("/{notice_id}", response_model=StaffNoticeOut, response_model_exclude_unset=True)
def update_notice(
    notice_id: int,
    body: NoticePatch,
    user: dict = Depends(require_permission("notices.manage")),
):
    # audit-exempt: edit_notice calls record_audit()
    return edit_notice(notice_id, body, user)


@router.delete("/{notice_id}", response_model=DeletedOut, response_model_exclude_unset=True)
def delete_notice(
    notice_id: int,
    user: dict = Depends(require_permission("notices.manage")),
):
    require_not_demo_mode("Deleting notices")
    # audit-exempt: remove_notice calls record_audit()
    remove_notice(notice_id, user["username"])
    return {"deleted": True, "id": notice_id}


@router.post("/{notice_id}/attachment", response_model=StaffNoticeOut, response_model_exclude_unset=True)
async def upload_notice_attachment(
    notice_id: int,
    file: UploadFile = File(...),
    alt_text: str = Form("", max_length=2000),
    user: dict = Depends(require_permission("notices.manage")),
):
    require_not_demo_mode("Uploading notice attachments")
    raw = await read_upload(file, NOTICE_FILE)

    # audit-exempt: store_attachment calls record_audit()
    return await run_in_threadpool(attachments.store_attachment, notice_id, file.filename, raw, alt_text=alt_text, user=user)


@router.get(
    "/{notice_id}/attachment/accessibility",
    response_model=FileProblemsOut, response_model_exclude_unset=True,
)
def notice_attachment_problems(notice_id: int, _: dict = Depends(require_permission("notices.manage"))):
    return attachments.attachment_problems(notice_id)


@router.get("/public/{notice_id}/attachment", dependencies=[Depends(require_public_card_enabled("notices"))], response_class=Response)
def download_notice_attachment(notice_id: int):
    found = attachments.public_file(notice_id)
    if isinstance(found, str):
        return RedirectResponse(found, status_code=303, headers={"Cache-Control": "no-store"})
    return StoredFileResponse(
        found.stored,
        media_type=found.media_type,
        headers={
            "Content-Disposition": f'{found.disposition}; filename="{found.filename}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "public, max-age=300",
        },
    )


@router.post(
    "/public/{notice_id}/respond", status_code=201, dependencies=[Depends(require_public_card_enabled("notices"))],
    response_model=NoticeResponseReceiptOut,
    response_model_exclude_unset=True,
)
def submit_notice_response(notice_id: int, body: NoticeResponseIn, request: Request):
    return responses.submit(notice_id, body, request=request)


@router.get("/{notice_id}/responses.csv", response_class=Response)
def export_notice_responses(notice_id: int, user: dict = Depends(require_permission("notices.manage"))):
    return responses.as_csv(notice_id, user["username"])


@router.get("/{notice_id}/responses", response_model=NoticeResponsePageOut, response_model_exclude_unset=True)
def list_notice_responses(
    response: Response,
    notice_id: int,
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _: dict = Depends(require_permission("notices.manage")),
):
    return responses.page_of(notice_id, response, limit, offset)


@router.get("/{notice_id}", response_model=StaffNoticeOut, response_model_exclude_unset=True)
def get_notice(notice_id: int, _: dict = Depends(require_permission("notices.manage"))):
    """One notice, for links to posts the list is not currently showing."""
    return listings.one_notice(notice_id)
