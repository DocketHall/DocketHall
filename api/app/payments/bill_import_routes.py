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

"""Endpoints for importing bills from CSV. The rules are in ``bill_imports``."""

import io

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response

from ..audit import record_audit
from ..auth.config import require_not_demo_mode
from ..csv_utils import safe_csv_writer
from . import bill_imports
from .bills import require_billing_staff
from .models import BillImportOut


router = APIRouter()

MAX_BILLS_CSV_BYTES = 5 * 1024 * 1024


@router.get("/bills/import-template.csv")
def download_bills_csv_template(_: dict = Depends(require_billing_staff)):
    buf = io.StringIO()
    w = safe_csv_writer(buf)
    w.writerow(["reference_number", "bill_type", "account_number", "payer_name", "payer_email", "service_address", "description", "amount_due", "due_date"])
    w.writerow(["UTIL-7K3QX9M2", "utility", "ACCT-1001", "Jane Resident", "jane@example.com", "101 Main St", "November Water & Sewer", "78.50", "2026-12-15"])
    w.writerow(["CIT-W4H8RT6P", "citation", "", "John Driver", "", "200 Oak Ave", "Overnight Street Parking", "35.00", "2026-12-01"])
    return Response(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="dockethall-bills-import-template.csv"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.post("/bills/import-csv", response_model=BillImportOut, response_model_exclude_unset=True)
async def import_bills_csv(
    file: UploadFile = File(...),
    send_emails: bool = Form(False),
    confirm: str = Form("", max_length=64),
    user: dict = Depends(require_billing_staff),
):
    """Import a file. One that changes existing bills is refused with the list of changes and their `confirm`
    code, and nothing is saved until the file is sent again with that code."""
    require_not_demo_mode("Importing bills CSV")

    raw = await file.read(MAX_BILLS_CSV_BYTES + 1)
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded CSV file is empty")
    if len(raw) > MAX_BILLS_CSV_BYTES:
        raise HTTPException(status_code=413, detail="CSV file exceeds 5 MB limit")

    def _import_and_audit() -> dict:
        done = bill_imports.import_bills(raw, user, send_emails=send_emails, confirm=confirm)
        counts = ", ".join(f"{key}={done[key]}" for key in ("created", "updated", "skipped", "emailed"))
        record_audit(user["username"], "bill.import_csv", "municipal_bills", "csv_import", counts)
        return done

    return await run_in_threadpool(_import_and_audit)
