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

"""Endpoints for utility bills, statement batches and late fees.

Each checks the request and the permission, and records the change. The rules are in ``billing``.
"""

import re
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response

from ...auth.config import require_not_demo_mode
from ...pdf.file_names import named_for_title
from . import billing
from .common import require_utilities_staff
from .models import GenerateBillIn
from .staff_answers import EmailedBillsOut, StatementBatchOut
from ...payments.models import BillOut
from ...payments.models import LateFeesOut


generate_router = APIRouter()
batches_router = APIRouter()
late_fees_router = APIRouter()


@generate_router.post("/generate-bill", status_code=201, response_model=BillOut, response_model_exclude_unset=True)
def generate_utility_bill(body: GenerateBillIn, user: dict = Depends(require_utilities_staff)):
    # audit-exempt: generate_statement calls record_audit()
    return billing.generate_statement(body, user["username"])


@batches_router.get("/batches", response_model=list[StatementBatchOut], response_model_exclude_unset=True)
def list_utility_batches(_: dict = Depends(require_utilities_staff)):
    return billing.list_batches()


@batches_router.post("/batches/{batch_id}/email", response_model=EmailedBillsOut, response_model_exclude_unset=True)
def email_utility_batch(batch_id: str, user: dict = Depends(require_utilities_staff)):
    """Email the customers of a batch that staff have checked."""
    # audit-exempt: billing.release_statements calls record_audit()
    require_not_demo_mode("Emailing utility statements")
    return billing.release_statements(batch_id.strip(), None, user["username"])


@batches_router.post("/bills/{bill_id}/email", response_model=EmailedBillsOut, response_model_exclude_unset=True)
def email_utility_bill(bill_id: int, user: dict = Depends(require_utilities_staff)):
    """Email the customer of one statement that staff have checked."""
    # audit-exempt: billing.release_statements calls record_audit()
    require_not_demo_mode("Emailing utility statements")
    return billing.release_statements("", bill_id, user["username"])


@batches_router.get("/batches/{batch_id}/statements.pdf", response_class=Response)
def download_utility_batch_pdf(
    batch_id: str,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
    offset: Annotated[int, Query(ge=0)] = 0,
    _: dict = Depends(require_utilities_staff),
):
    batch = batch_id.strip()
    pdf = billing.batch_pdf(batch, limit, offset)
    safe_batch = re.sub(r"[^A-Za-z0-9._-]+", "_", batch).strip("._") or "batch"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": named_for_title(pdf, f"{safe_batch}_statements", suffix=safe_batch),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@late_fees_router.post("/apply-late-fees", response_model=LateFeesOut, response_model_exclude_unset=True)
def apply_utility_late_fees(
    send_emails: bool = True,
    user: dict = Depends(require_utilities_staff),
):
    """Apply city-configured flat or percentage late fees to overdue utility bills and sync account balances."""
    # audit-exempt: late_fees.charge_now calls record_audit()
    if send_emails:
        require_not_demo_mode("Sending utility late fee emails")
    return billing.apply_utility_late_fees(send_emails=send_emails, user=user)
