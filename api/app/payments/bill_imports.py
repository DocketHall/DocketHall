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

"""Bulk import of bills from CSV."""

import csv
import io
import secrets
import uuid
from itertools import islice

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response

from .. import mail
from ..audit import record_audit
from ..auth.config import require_not_demo_mode
from ..blog_utils import validate_optional_email
from ..csv_utils import safe_csv_writer
from ..db import pool
from ..registry import is_feature_enabled
from ..utility_balances import lock_utility_accounts, sync_utility_account_balance
from .bills import _TERMINAL_BILL_STATUSES, lookup_hint, pay_link, require_bill_type_permission, require_billing_staff, validate_bill_amount
from .schema import normalize_date
from .models import BillImportOut
from ..money import read_cents
from ..rows import returned_row


router = APIRouter()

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


MAX_BILLS_CSV_BYTES = 5 * 1024 * 1024


MAX_BILLS_CSV_ROWS = 5000


MAX_BILLS_CSV_EMAILS = 200


@router.post("/bills/import-csv", response_model=BillImportOut, response_model_exclude_unset=True)
async def import_bills_csv(  # noqa: C901, PLR0915
    request: Request,
    file: UploadFile = File(...),
    send_emails: bool = Form(False),
    user: dict = Depends(require_billing_staff),
):
    require_not_demo_mode("Importing bills CSV")

    raw = await file.read(MAX_BILLS_CSV_BYTES + 1)
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded CSV file is empty")
    if len(raw) > MAX_BILLS_CSV_BYTES:
        raise HTTPException(status_code=413, detail="CSV file exceeds 5 MB limit")

    def _run_import() -> dict:  # noqa: C901, PLR0912, PLR0915
        text = raw.decode("utf-8-sig", errors="replace")
        reader = csv.DictReader(io.StringIO(text))
        created = 0
        updated = 0
        skipped = 0
        emailed = 0
        processed_rows = 0
        errors: list[dict] = []

        def reject(ref_text: str, reason: str) -> None:
            errors.append({"row": processed_rows + 1, "reference_number": ref_text, "error": reason})

        affected_utility_accounts: set[str] = set()
        pending_emails: list[tuple[str, str, str, str]] = []
        with pool.connection() as conn, conn.transaction():
            listed = list(islice(csv.DictReader(io.StringIO(text)), MAX_BILLS_CSV_ROWS))
            current = conn.execute(
                "SELECT account_number FROM municipal_bills WHERE bill_type = 'utility' AND reference_number = ANY(%s)",
                ([(r.get("reference_number") or "").strip().upper() for r in listed],),
            ).fetchall()
            lock_utility_accounts(conn, [r.get("account_number") for r in listed] + [r[0] for r in current])
            for row in reader:
                processed_rows += 1
                if processed_rows > MAX_BILLS_CSV_ROWS:
                    raise HTTPException(status_code=400, detail=f"CSV import exceeds maximum of {MAX_BILLS_CSV_ROWS} rows")
                btype = (row.get("bill_type") or "utility").strip().lower()
                if btype not in ("utility", "citation", "license", "misc"):
                    btype = "utility"
                require_bill_type_permission(user, btype)
                if btype == "utility" and not is_feature_enabled("utilities", "csv_import"):
                    raise HTTPException(status_code=404, detail="Utility CSV import is turned off")
                ref = (row.get("reference_number") or "").strip().upper()
                row_label = ref or (row.get("account_number") or row.get("payer_name") or "").strip()
                try:
                    amt = validate_bill_amount(row.get("amount_due") or "", field_name="amount_due", allow_zero=False)
                except HTTPException as exc:
                    skipped += 1
                    reject(row_label, str(exc.detail))
                    continue
                acct = (row.get("account_number") or "").strip()
                pname = (row.get("payer_name") or "").strip()
                try:
                    pemail = validate_optional_email(row.get("payer_email") or "")
                except ValueError:
                    skipped += 1
                    reject(row_label, "Invalid payer_email")
                    continue
                addr = (row.get("service_address") or "").strip()
                desc = (row.get("description") or "").strip()
                try:
                    due = normalize_date(row.get("due_date") or "")
                except ValueError:
                    skipped += 1
                    reject(row_label, "Invalid due_date; expected YYYY-MM-DD or MM/DD/YYYY")
                    continue
                if not ref:
                    tmp_ref = f"{btype[:4].upper()}-TMP-{uuid.uuid4().hex[:8].upper()}"
                    inserted = returned_row(conn.execute(
                        "INSERT INTO municipal_bills "
                        "(reference_number, bill_type, account_number, payer_name, payer_email, "
                        " service_address, description, amount_due_cents, due_date, created_by) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
                        (tmp_ref, btype, acct, pname, pemail, addr, desc, read_cents(amt), due, user["username"]),
                    ))
                    ref = f"{btype[:4].upper()}-{inserted[0]:05d}-{secrets.token_hex(4).upper()}"
                    conn.execute(
                        "UPDATE municipal_bills SET reference_number = %s WHERE id = %s",
                        (ref, inserted[0]),
                    )
                    created += 1
                    if btype == "utility" and acct:
                        affected_utility_accounts.add(acct)
                else:
                    exists = conn.execute(
                        "SELECT id, bill_type, payment_status, account_number "
                        "FROM municipal_bills WHERE reference_number = %s",
                        (ref,),
                    ).fetchone()
                    if exists:
                        require_bill_type_permission(user, exists["bill_type"])
                        if (exists["payment_status"] or "").strip().lower() in _TERMINAL_BILL_STATUSES:
                            skipped += 1
                            reject(row_label, f"Bill is already {exists['payment_status']} and was not changed")
                            continue
                    upserted = conn.execute(
                        "INSERT INTO municipal_bills "
                        "(reference_number, bill_type, account_number, payer_name, payer_email, "
                        " service_address, description, amount_due_cents, due_date, created_by) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                        "ON CONFLICT (reference_number) DO UPDATE SET "
                        "bill_type = EXCLUDED.bill_type, account_number = EXCLUDED.account_number, "
                        "payer_name = EXCLUDED.payer_name, payer_email = EXCLUDED.payer_email, "
                        "service_address = EXCLUDED.service_address, description = EXCLUDED.description, "
                        "amount_due_cents = CASE WHEN municipal_bills.payment_status = 'unpaid' THEN EXCLUDED.amount_due_cents ELSE municipal_bills.amount_due_cents END, "
                        "due_date = EXCLUDED.due_date, updated_at = now() "
                        "WHERE municipal_bills.payment_status NOT IN ('paid', 'certified_to_tax', 'rolled_over') "
                        "RETURNING id",
                        (ref, btype, acct, pname, pemail, addr, desc, read_cents(amt), due, user["username"]),
                    ).fetchone()
                    if not upserted:
                        skipped += 1
                        reject(row_label, "Bill is already settled and was not changed")
                        continue
                    if exists:
                        updated += 1
                        if exists["bill_type"] == "utility" and exists["account_number"]:
                            affected_utility_accounts.add(exists["account_number"])
                    else:
                        created += 1
                    if btype == "utility" and acct:
                        affected_utility_accounts.add(acct)
                if send_emails and pemail and "@" in pemail and len(pending_emails) < MAX_BILLS_CSV_EMAILS:
                    pending_emails.append((
                        pemail,
                        f"[DocketHall] New {btype.title()} Statement — {ref}",
                        f"Hello {pname or 'Resident'},\n\nA municipal statement ({ref}) for {amt} has been issued ({desc or btype}). Due date: {due or 'Upon receipt'}.\n\n{lookup_hint(btype, ref)}",
                        ref,
                    ))
            if affected_utility_accounts:
                for util_acct in sorted(affected_utility_accounts):
                    sync_utility_account_balance(conn, util_acct)
            for recipient, subject, body_txt, ref_num in pending_emails:
                mail.send_direct_email(
                    [recipient],
                    subject,
                    body_txt,
                    link_path=pay_link(ref_num),
                    request=request,
                    conn=conn,
                )
                emailed += 1
        record_audit(user["username"], "bill.import_csv", "municipal_bills", "csv_import", f"created={created}, updated={updated}, skipped={skipped}, emailed={emailed}")
        return {"created": created, "updated": updated, "skipped": skipped, "emailed": emailed, "errors": errors}

    return await run_in_threadpool(_run_import)
