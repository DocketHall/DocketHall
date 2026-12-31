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

"""Endpoints for changing a case, recording visits and printing its notice.

The rules are in ``casework``, ``reinspections`` and ``violation_notices``.
"""
import re

from fastapi import APIRouter, Depends
from fastapi.responses import Response

from ...auth.config import require_not_demo_mode
from ...auth.sessions import require_permission
from ...answers.paging import PAGE_SIZE, Limit, Offset, cut_page
from . import reinspections, violation_notices
from .casework import edit_complaint
from .models import ComplaintPatchIn, ReinspectionIn
from ...pdf.file_names import named_for_title
from .staff_answers import StaffComplaintOut, ReinspectionQueueOut

router = APIRouter()


@router.patch("/{complaint_id}", response_model=StaffComplaintOut, response_model_exclude_unset=True)
def update_complaint(
    complaint_id: int,
    body: ComplaintPatchIn,
    user: dict = Depends(require_permission("complaints.manage")),
):
    # audit-exempt: edit_complaint calls record_audit()
    return edit_complaint(complaint_id, body, user)


@router.get("/reinspections/queue", response_model=list[ReinspectionQueueOut], response_model_exclude_unset=True)
def list_reinspection_queue(
    response: Response, limit: Limit = PAGE_SIZE, offset: Offset = 0,
    _: dict = Depends(require_permission("complaints.manage")),
):
    """Open enforcement cases with a scheduled reinspection date or NOV compliance deadline."""
    return cut_page(response, reinspections.waiting_cases(limit + 1, offset), limit, offset)


@router.post(
    "/{complaint_id}/reinspections", status_code=201, response_model=StaffComplaintOut, response_model_exclude_unset=True,
)
def add_reinspection(
    complaint_id: int,
    body: ReinspectionIn,
    user: dict = Depends(require_permission("complaints.manage")),
):
    # audit-exempt: add_visit calls record_audit()
    return reinspections.add_visit(complaint_id, body, user)


@router.delete(
    "/{complaint_id}/reinspections/{reinsp_id}", dependencies=[Depends(require_permission("complaints.delete"))],
    response_model=StaffComplaintOut, response_model_exclude_unset=True,
)
def delete_reinspection(
    complaint_id: int,
    reinsp_id: int,
    user: dict = Depends(require_permission("complaints.manage")),
):
    # audit-exempt: delete_visit calls record_audit()
    require_not_demo_mode("Deleting reinspections")
    return reinspections.delete_visit(complaint_id, reinsp_id, user)


@router.get("/{complaint_id}/nov-pdf", response_class=Response)
def get_nov_pdf(
    complaint_id: int,
    _: dict = Depends(require_permission("complaints.manage")),
):
    pdf, number = violation_notices.notice_pdf(complaint_id)
    safe_number = re.sub(r"[^A-Za-z0-9._-]+", "_", number).strip("._") or f"complaint-{complaint_id}"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": named_for_title(pdf, f"{safe_number}-nov"),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )
