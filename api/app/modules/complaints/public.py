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

"""Endpoints for filing and finding complaints and work orders, for the public, residents and staff.

The rules are in ``filing``, ``listings``, ``settings`` and ``work_orders``.
"""
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, Request, Response, UploadFile

from ...auth.config import require_not_demo_mode
from ...auth.roles import has_permission
from ...auth.sessions import current_user, in_person, require_permission
from ...db import pool
from ...answers.paging import Limit, Offset, PAGE_SIZE, Search, cut_page
from ...limits.public_limits import enforce_visitor_limit
from ...refusals import NotFound
from ...registry import is_public_card_enabled, require_public_card_enabled
from ...storage import WORK_ORDER_PHOTO, read_upload, StoredFileResponse
from . import listings, settings, work_orders
from .answers import (
    ComplaintSettingsOut,
    FiledComplaintOut,
    PhotoAddedOut,
    PublicComplaintLogOut,
    PublicComplaintOut,
    WorkOrderOut,
    WorkOrderStatusOut,
)
from .case_view import follows_own_cases, load_staff_case
from .filing import create_complaint_row
from .models import ComplaintCreateIn, ComplaintSettingsIn, PublicWorkOrderIn, WorkOrderIn, WorkOrderPatch
from .schema import load_complaint_settings
from .work_orders import add_work_order, edit_work_order
from ...answers import DeletedOut
from .staff_answers import StaffComplaintOut, ComplaintPageOut, MyComplaintsOut, StaffWorkOrderOut

router = APIRouter()

# Of each kind, from one internet address in a day, which a library or city hall may share.
_MAX_FILINGS_PER_VISITOR = 50


@router.get("/settings", response_model=ComplaintSettingsOut, response_model_exclude_unset=True)
def get_complaint_settings(request: Request):
    if not is_public_card_enabled("complaints"):
        user = current_user(request)
        if not user or not any(has_permission(user, p) for p in ("complaints.manage", "complaints.settings")):
            raise NotFound("Not found")
    with pool.connection() as conn:
        return load_complaint_settings(conn)


@router.put("/settings", response_model=ComplaintSettingsOut, response_model_exclude_unset=True)
def update_complaint_settings(
    body: ComplaintSettingsIn,
    user: dict = Depends(require_permission("complaints.settings")),
):
    # audit-exempt: save_settings calls record_audit()
    return settings.save_settings(body, user["username"])


@router.post("/public", dependencies=[Depends(require_public_card_enabled("complaints"))], response_model=FiledComplaintOut, response_model_exclude_unset=True)
def file_public_complaint(body: ComplaintCreateIn, request: Request):
    """Public / anonymous complaint filing endpoint (no fee, confidential complainant protection)."""
    enforce_visitor_limit(request, "complaints_filed", _MAX_FILINGS_PER_VISITOR, 86400)
    user = in_person(current_user(request))
    return create_complaint_row(body, user, allow_staff_channel=False, request=request)


@router.post("", response_model=StaffComplaintOut, response_model_exclude_unset=True)
def file_complaint(
    body: ComplaintCreateIn,
    request: Request,
    user: dict = Depends(require_permission("complaints.submit", "complaints.manage")),
):
    """Authenticated complaint filing (resident/applicant or staff logging an oral complaint)."""
    # audit-exempt: logged in complaint_activity_log via create_complaint_row
    is_staff = has_permission(user, "complaints.manage")
    if not is_staff:
        enforce_visitor_limit(request, "complaints_filed", _MAX_FILINGS_PER_VISITOR, 86400)
    return create_complaint_row(body, user, allow_staff_channel=is_staff, request=request)


@router.get("/public-log", dependencies=[Depends(require_public_card_enabled("complaints"))], response_model=PublicComplaintLogOut, response_model_exclude_unset=True)
def public_complaint_log(
    response: Response,
    q: Search = "",
    status: str = Query("", max_length=32),
    ordinance: str = Query("", max_length=120),
    limit: int = Query(100, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    """Public Complaint Log Book (Section 618.025).
    Complainant names, contact info, internal notes, and confidential files are stripped.
    """
    return {"items": cut_page(response, listings.public_log(q, status, ordinance, limit + 1, offset), limit, offset)}


@router.get("/public-lookup", dependencies=[Depends(require_public_card_enabled("complaints"))], response_model=PublicComplaintOut, response_model_exclude_unset=True)
def public_complaint_lookup(request: Request, number: str = Query(..., min_length=3, max_length=64)):
    """Public status lookup by tracking number (MN Stat. 13.44 compliant)."""
    return listings.public_case(number, request)


@router.get("/mine", response_model=MyComplaintsOut, response_model_exclude_unset=True)
def my_complaints(
    response: Response, limit: Limit = 200, offset: Offset = 0,
    user: dict = Depends(require_permission("complaints.submit", "complaints.manage")),
):
    """Complaints filed by the current logged-in user, and the 311 requests sent with their verified email."""
    # A token that may not track its owner's reports lists none: working on complaints does not show who complained.
    if not follows_own_cases(user):
        return {"items": [], "service_requests": []}
    return {
        "items": cut_page(response, listings.filed_by(user, limit + 1, offset), limit, offset),
        "service_requests": listings.service_requests_of(user, limit),
    }


@router.get("", response_model=ComplaintPageOut, response_model_exclude_unset=True)
def list_complaints_staff(
    response: Response,
    q: Search = "",
    status: str = Query("", max_length=32),
    limit: int = Query(500, ge=1, le=500),
    offset: int = Query(0, ge=0),
    user: dict = Depends(require_permission("complaints.manage")),
):
    """Staff complaint queue; confidential complainant fields require complaints.view_private."""
    items, stats = listings.staff_queue(user, q, status, limit + 1, offset)
    return {"items": cut_page(response, items, limit, offset), "stats": stats}


@router.get("/{complaint_id:int}", response_model=StaffComplaintOut, response_model_exclude_unset=True)
def get_complaint_staff(complaint_id: int, user: dict = Depends(require_permission("complaints.manage"))):
    """One case for the staff workspace, whatever page or filter the queue is showing."""
    with pool.connection() as conn:
        return load_staff_case(conn, complaint_id, user)


# ------------------------------------------------------------------ Public Works 311 Service Requests & Work Orders


@router.post("/work-orders/public", status_code=201, dependencies=[Depends(require_public_card_enabled("complaints"))], response_model=WorkOrderOut, response_model_exclude_unset=True)
def submit_public_311_request(body: PublicWorkOrderIn, request: Request):
    enforce_visitor_limit(request, "service_requests_filed", _MAX_FILINGS_PER_VISITOR, 86400)
    return work_orders.add_public_request(body, request)


@router.post("/work-orders/public/photo", status_code=201, dependencies=[Depends(require_public_card_enabled("complaints"))], response_model=PhotoAddedOut)
def add_public_311_photo(
    request: Request, file: UploadFile = File(...), work_order_number: str = Form(..., max_length=64),
):
    """The photo that goes with a request just sent."""
    # audit-exempt: add_photo calls record_audit()
    require_not_demo_mode("Uploading photos")
    raw = read_upload(file, WORK_ORDER_PHOTO)
    work_orders.add_photo(work_order_number, file.filename, raw, request)
    return {"added": True}


@router.get("/work-orders/{wo_id}/photo", dependencies=[Depends(require_permission("complaints.work_orders"))], response_class=Response)
def download_work_order_photo(wo_id: int):
    stored, media_type, name = work_orders.open_photo(wo_id)
    return StoredFileResponse(
        stored,
        media_type=media_type,
        headers={
            "Content-Disposition": f'inline; filename="{name}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/work-orders/public-lookup", dependencies=[Depends(require_public_card_enabled("complaints"))], response_model=WorkOrderStatusOut, response_model_exclude_unset=True)
def lookup_public_311_request(request: Request, work_order_number: str = Query("", max_length=64)):
    return work_orders.look_up(work_order_number, request)


@router.get("/work-orders", response_model=list[StaffWorkOrderOut], response_model_exclude_unset=True)
def list_work_orders(
    response: Response,
    status: Annotated[str, Query(max_length=64)] = "",
    _: dict = Depends(require_permission("complaints.work_orders")),
    limit: Limit = PAGE_SIZE,
    offset: Offset = 0,
):
    with pool.connection() as conn:
        rows = work_orders.find_orders(conn, status, limit + 1, offset)
    return cut_page(response, rows, limit, offset)


@router.post("/work-orders", status_code=201, response_model=StaffWorkOrderOut, response_model_exclude_unset=True)
def create_work_order_staff(body: WorkOrderIn, user: dict = Depends(require_permission("complaints.work_orders"))):
    # audit-exempt: add_work_order calls record_audit()
    return add_work_order(body, user)


@router.patch("/work-orders/{wo_id}", response_model=StaffWorkOrderOut, response_model_exclude_unset=True)
def update_work_order(wo_id: int, body: WorkOrderPatch, user: dict = Depends(require_permission("complaints.work_orders"))):
    # audit-exempt: edit_work_order calls record_audit()
    return edit_work_order(wo_id, body, user)


@router.delete(
    "/work-orders/{wo_id}", dependencies=[Depends(require_permission("complaints.delete"))],
    response_model=DeletedOut, response_model_exclude_unset=True,
)
def delete_work_order(wo_id: int, user: dict = Depends(require_permission("complaints.work_orders"))):
    # audit-exempt: delete_order calls record_audit()
    require_not_demo_mode("Deleting work orders")
    work_orders.delete_order(wo_id, user)
    return {"deleted": True, "id": wo_id}
