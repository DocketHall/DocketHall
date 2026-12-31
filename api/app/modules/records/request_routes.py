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

"""Addresses for requests for public records, from residents and staff."""
from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, Response, UploadFile
from fastapi.concurrency import run_in_threadpool

from ...values.dates import day_text
from ...auth.config import require_not_demo_mode
from ...auth.sessions import require_permission
from ...db import pool
from ...limits.lookup_guard import NumberGuard
from ...values.money import format_cents
from ...answers.paging import Search, cut_page
from ...limits.public_limits import enforce_visitor_limit
from ...registry import require_public_card_enabled
from ...db.rows import Row
from ...storage import RECORD_FILE, read_upload
from .queries import find_request, find_request_by_number, matching_requests
from .answers import RecordsRequestReceiptOut, RecordsRequestStatusOut
from .files import send_request_file, store_request_file
from .models import FoiaRequestIn, FoiaRequestPatch
from .requests import edit_foia_request, remove_request, request_answer, requests_as_csv, submit_request
from ...answers import DeletedOut
from .staff_answers import FoiaRequestOut

router = APIRouter(prefix="/api/records", tags=["records"])

# From one internet address in a day, which a library or city hall may share.
_MAX_REQUESTS_PER_VISITOR = 50

_REQUEST_NUMBERS = NumberGuard("records-requests", r"PRR-[0-9]{4}-[0-9]{4,}-[0-9A-F]{12}")


def _read_request(number: str) -> Row | None:
    with pool.connection() as conn:
        return find_request_by_number(conn, number)


@router.post("/requests/public", status_code=201, dependencies=[Depends(require_public_card_enabled("records"))], response_model=RecordsRequestReceiptOut, response_model_exclude_unset=True)
def submit_public_foia_request(body: FoiaRequestIn, request: Request):
    enforce_visitor_limit(request, "records_requests", _MAX_REQUESTS_PER_VISITOR, 86400)
    row = submit_request(body, request)
    return {
        "request_number": row["request_number"],
        "subject": row["subject"],
        "status": row["status"],
        "due_date": day_text(row["due_date"]),
        "created_at": row["created_at"].isoformat() if row["created_at"] else None,
        **({"receipt_held_back": True} if row["receipt_held_back"] else {}),
    }


@router.get("/requests/public-lookup", dependencies=[Depends(require_public_card_enabled("records"))], response_model=RecordsRequestStatusOut, response_model_exclude_unset=True)
def lookup_public_foia_request(request: Request, request_number: str = Query("", max_length=64)):
    if not request_number.strip():
        raise HTTPException(status_code=400, detail="Request number is required")
    row = _REQUEST_NUMBERS.find(request_number, request, _read_request)
    if not row:
        raise HTTPException(status_code=404, detail="Records request not found")
    return {
        "request_number": row["request_number"],
        "subject": row["subject"],
        "department": row["department"],
        "status": row["status"],
        "due_date": day_text(row["due_date"]),
        "fee_estimate": format_cents(row["fee_estimate_cents"]),
        "response_notes": row["response_notes"],
        "fulfillment_filename": row["fulfillment_filename"] or "",
        "fulfilled_at": row["fulfilled_at"].isoformat() if row["fulfilled_at"] else None,
        "created_at": row["created_at"].isoformat() if row["created_at"] else None,
    }


@router.post("/requests/{req_id}/fulfillment-file", response_model=FoiaRequestOut, response_model_exclude_unset=True)
async def upload_foia_fulfillment_file(
    req_id: int,
    file: UploadFile = File(...),
    user: dict = Depends(require_permission("records.manage")),
):
    require_not_demo_mode("Uploading FOIA fulfillment files")
    raw = await read_upload(file, RECORD_FILE)
    # audit-exempt: store_request_file calls record_audit()
    return await run_in_threadpool(store_request_file, req_id, file.filename, raw, user)


@router.get("/requests/public-download/{request_number}", dependencies=[Depends(require_public_card_enabled("records"))], response_class=Response)
def download_foia_fulfillment_file(request_number: str, request: Request):
    row = _REQUEST_NUMBERS.find(request_number, request, _read_request)
    if not row or row["status"] not in ("ready", "fulfilled"):
        raise HTTPException(status_code=404, detail="Fulfillment file not available")
    return send_request_file(row)


@router.get("/requests/{req_id}/fulfillment-file", response_class=Response)
def download_foia_fulfillment_file_staff(
    req_id: int,
    _: dict = Depends(require_permission("records.manage")),
):
    """Staff copy of the packet, available whatever the request status or public card settings."""
    with pool.connection() as conn:
        row = find_request(conn, req_id)
    return send_request_file(row)


@router.get("/requests/export.csv", response_class=Response)
def export_foia_requests(user: dict = Depends(require_permission("records.manage"))):
    return requests_as_csv(user["username"])


@router.get("/requests", response_model=list[FoiaRequestOut], response_model_exclude_unset=True)
def list_foia_requests(
    response: Response,
    status: str = Query("", max_length=64),
    q: Search = "",
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _: dict = Depends(require_permission("records.manage")),
):
    with pool.connection() as conn:
        rows = matching_requests(conn, status=status.strip().lower(), words=q.strip(), limit=limit + 1, offset=offset)
    return [request_answer(r) for r in cut_page(response, rows, limit, offset)]


@router.patch("/requests/{req_id}", response_model=FoiaRequestOut, response_model_exclude_unset=True)
def update_foia_request(
    req_id: int,
    body: FoiaRequestPatch,
    user: dict = Depends(require_permission("records.manage")),
):
    # audit-exempt: edit_foia_request calls record_audit()
    return edit_foia_request(req_id, body, user)


@router.delete("/requests/{req_id}", response_model=DeletedOut, response_model_exclude_unset=True)
def delete_foia_request(req_id: int, user: dict = Depends(require_permission("records.manage"))):
    # audit-exempt: remove_request calls record_audit()
    remove_request(req_id, user)
    return {"deleted": True, "id": req_id}
