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

"""Addresses for contracts, resolutions and other documents, for residents and staff."""
from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from fastapi.concurrency import run_in_threadpool

from ...auth.config import require_not_demo_mode
from ...auth.roles import has_permission
from ...auth.sessions import require_permission
from ...db import pool
from ...answers.paging import Search, cut_page
from ...registry import require_public_card_enabled
from ...storage import RECORD_FILE, read_upload
from . import documents, files
from .answers import RecordFiltersOut, RecordOut
from .models import RecordCreateIn, RecordPatchIn
from ...answers import DeletedOut
from .staff_answers import RecordPageOut, StaffRecordOut
from ...pdf.answers import PdfReportOut
from ...pdf.answers import FileProblemsOut

router = APIRouter(prefix="/api/records", tags=["records"])


@router.get("/public", dependencies=[Depends(require_public_card_enabled("records"))], response_model=list[RecordOut], response_model_exclude_unset=True)
def list_public_records(
    response: Response,
    q: Search = "",
    category: str = Query("", max_length=120),
    year: str = Query("", max_length=16),
    limit: int = 200,
    offset: int = 0,
):
    safe_limit = max(1, min(int(limit), 500))
    safe_offset = max(0, int(offset))
    with pool.connection() as conn:
        rows = documents.list_public(conn, category=category, year=year, words=q, limit=safe_limit + 1, offset=safe_offset)
        return documents.public_answers(conn, cut_page(response, rows, safe_limit, safe_offset))


@router.get("/public/filters", dependencies=[Depends(require_public_card_enabled("records"))], response_model=RecordFiltersOut)
def list_public_record_filters():
    with pool.connection() as conn:
        return documents.public_filters(conn)


@router.get("/public/files/{file_id}/download", dependencies=[Depends(require_public_card_enabled("records"))], response_class=Response)
def download_public_file(file_id: int):
    return files.send_public_file(file_id)


@router.get("", response_model=RecordPageOut, response_model_exclude_unset=True)
def list_records(
    response: Response,
    q: Search = "",
    category: str = Query("", max_length=120),
    status: str = Query("", max_length=64),
    expiring_only: bool = False,
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    user: dict = Depends(require_permission("records.view", "records.manage")),
):
    with pool.connection() as conn:
        rows, expiring_count = documents.list_for_staff(
            conn, category=category, status=status, words=q, expiring_only=expiring_only, limit=limit + 1, offset=offset
        )
        rows = cut_page(response, rows, limit, offset)
        items = documents.record_answers(conn, rows, include_internal=has_permission(user, "records.manage"))
        categories = documents.categories_in_use(conn)
    return {"items": items, "expiring_count": expiring_count, "categories": categories}


@router.post("", status_code=201, response_model=StaffRecordOut, response_model_exclude_unset=True)
def create_record(
    body: RecordCreateIn,
    user: dict = Depends(require_permission("records.manage")),
):
    # audit-exempt: documents.add_record calls record_audit()
    return documents.add_record(body, user)


@router.patch("/{doc_id}", response_model=StaffRecordOut, response_model_exclude_unset=True)
def update_record(
    doc_id: int,
    body: RecordPatchIn,
    user: dict = Depends(require_permission("records.manage")),
):
    # audit-exempt: documents.edit_record calls record_audit()
    return documents.edit_record(doc_id, body, user)


@router.delete("/{doc_id}", response_model=DeletedOut, response_model_exclude_unset=True)
def delete_record(doc_id: int, user: dict = Depends(require_permission("records.manage"))):
    # audit-exempt: documents.remove_record calls record_audit()
    documents.remove_record(doc_id, user)
    return {"deleted": True, "id": doc_id}


@router.post("/{doc_id}/files", status_code=201, response_model=StaffRecordOut, response_model_exclude_unset=True)
async def upload_record_file(
    doc_id: int,
    file: UploadFile = File(...),
    title: str = Form("", max_length=300),
    user: dict = Depends(require_permission("records.manage")),
):
    require_not_demo_mode("Uploading repository files")
    await run_in_threadpool(files.check_record_exists, doc_id)
    raw = await read_upload(file, RECORD_FILE)
    # audit-exempt: files.add_file calls record_audit()
    return await run_in_threadpool(
        files.add_file, doc_id, file.filename, raw, title=title, user=user
    )


@router.get("/files/{file_id}/download", response_class=Response)
def download_record_file(
    file_id: int,
    _: dict = Depends(require_permission("records.view", "records.manage")),
):
    return files.send_staff_file(file_id)


@router.get(
    "/files/{file_id}/compliance", response_model=PdfReportOut, response_model_exclude_unset=True,
)
def check_record_file_compliance(
    file_id: int,
    _: dict = Depends(require_permission("records.view", "records.manage")),
):
    return files.check_file(file_id)


@router.get(
    "/files/{file_id}/accessibility", response_model=FileProblemsOut, response_model_exclude_unset=True,
)
def record_file_problems(
    file_id: int,
    _: dict = Depends(require_permission("records.view", "records.manage")),
):
    return files.file_problems(file_id)


@router.delete("/{doc_id}/files/{file_id}", response_model=StaffRecordOut, response_model_exclude_unset=True)
def delete_record_file(
    doc_id: int,
    file_id: int,
    user: dict = Depends(require_permission("records.manage")),
):
    require_not_demo_mode("Deleting repository files")
    # audit-exempt: files.remove_file calls record_audit()
    return files.remove_file(doc_id, file_id, user)


@router.get("/{doc_id}", response_model=StaffRecordOut, response_model_exclude_unset=True)
def get_record(
    doc_id: int,
    user: dict = Depends(require_permission("records.view", "records.manage")),
):
    """One record, for links to records the list is not currently showing."""
    with pool.connection() as conn:
        return documents.get_record_or_404(conn, doc_id, include_internal=has_permission(user, "records.manage"))
