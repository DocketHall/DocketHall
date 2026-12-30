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


from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.concurrency import run_in_threadpool

from ..audit import record_audit
from ..auth.config import require_not_demo_mode
from ..csv_utils import csv_download
from ..storage import SPREADSHEET, read_upload
from . import bill_imports
from .bill_access import bill_types_allowed_for
from .bills import require_billing_staff
from .models import BillImportOut


router = APIRouter()


@router.get("/bills/import-template.csv")
def download_bills_csv_template(user: dict = Depends(require_billing_staff)):
    """The headings, with an example of each kind of bill this person may import: a file with another kind is refused."""
    allowed = bill_types_allowed_for(user)
    lines: list[list] = [["reference_number", "bill_type", "account_number", "payer_name", "payer_email", "service_address", "description", "amount_due", "due_date"]]
    examples = [
        ["UTIL-7K3QX9M2", "utility", "ACCT-1001", "Jane Resident", "jane@example.com", "101 Main St", "November Water & Sewer", "78.50", "2026-12-15"],
        ["CIT-W4H8RT6P", "citation", "", "John Driver", "", "200 Oak Ave", "Overnight Street Parking", "35.00", "2026-12-01"],
        ["LIC-R5J9NB3D", "license", "", "Corner Cafe", "", "12 Main St", "Food license", "150.00", "2026-12-31"],
    ]
    lines += [line for line in examples if line[1] in allowed]
    return csv_download("dockethall-bills-import-template.csv", lines, log=None)


@router.post("/bills/import-csv", response_model=BillImportOut, response_model_exclude_unset=True)
async def import_bills_csv(
    file: UploadFile = File(...),
    send_emails: bool = Form(False),
    user: dict = Depends(require_billing_staff),
):
    """Import a file. One that changes existing bills asks first, and nothing is saved until staff agree."""
    require_not_demo_mode("Importing bills CSV")

    raw = await read_upload(file, SPREADSHEET)

    def _import_and_audit() -> dict:
        done = bill_imports.import_bills(raw, user, send_emails=send_emails)
        counts = ", ".join(f"{key}={done[key]}" for key in ("created", "updated", "skipped", "emailed"))
        record_audit(user["username"], "bill.import_csv", "municipal_bills", "csv_import", counts)
        return done

    return await run_in_threadpool(_import_and_audit)
