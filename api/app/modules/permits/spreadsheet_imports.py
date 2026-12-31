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

"""CSV imports of parcels, contractors and past permits."""
import re
import uuid
from datetime import date, timedelta
from fastapi import APIRouter, Depends, File, Response, UploadFile
from psycopg import sql

from ...refusals import Refusal
from ...values.civic_time import city_today
from ...values.dates import parse_optional_date
from ...saving.ask_first import ask_first
from ...audit import record_audit
from ...answers.csv_utils import csv_download, read_csv_upload
from ...storage import SPREADSHEET, read_upload_now
from ...auth.config import require_not_demo_mode
from ...auth.sessions import require_permission
from ...values.email_addresses import validate_optional_email
from ...values.field_errors import error_text
from ...db import pool
from ...db.rows import Conn, require_row, returned_row
from .activity import log_activity
from . import queries
from .contractors.changes import save_contractor
from .contractors.licenses import contractor_update_summary, refuse_approving_expired_license
from .models import (
    CONTRACTOR_STATUSES,
)
from .fees.totals import read_listed_fee
from .licensing_staff import require_licensing_staff
from .parcels.property_links import link_permits_to_parcels
from .status.revocation import follow_contractor_status
from .schema import PERMIT_KINDS, STORED_PAYMENT_STATUSES, STORED_PERMIT_STATUSES, REVOCATION_REASON_LIMIT, UNDECIDED_PERMIT_STATUSES
from .review.workflow import seed_permit_workflow_steps
from ...text.words import counted
from .staff_answers import CsvImportOut

_PERMIT_NUMBER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
router = APIRouter()


# A draft is an applicant's unfinished application. An imported permit has no applicant, so nobody could finish it,
# and the review queue does not list drafts.
_PAST_PERMIT_STATUSES = tuple(s for s in STORED_PERMIT_STATUSES if s != "draft")


def _ask_before_importing(what: str, added: int, changed: int, skipped: int) -> None:
    """Call it inside the transaction, once every row is written: without a yes, none of them is kept."""
    if not added + changed:
        return
    ask_first(
        "permits.import", f"Import {counted(added + changed, what)}?",
        because=[
            f"New: {added}." if added else "",
            f"Already on file: {changed}. What the file says replaces their details." if changed else "",
            f"Rows left out because something in them is wrong: {skipped}." if skipped else "",
            "An import cannot be undone as a whole.",
        ],
        button="Import", danger=bool(changed),
    )


@router.get("/parcels/import-template.csv", response_class=Response)
def download_parcel_import_template(_: dict = Depends(require_permission("permits.manage"))):
    lines = [
        [
            "parcel_id", "address", "building_name", "suite_name", "owner_name", "lot", "block", "section", "notes",
        ],
        [
            "12-030-21-01", "312 Cedar Lane", "", "", "Jane Doe", "4", "2", "12", "Single family residential",
        ],
    ]
    return csv_download("parcels_import_template.csv", lines, log=None)


@router.post("/parcels/import-csv", response_model=CsvImportOut, response_model_exclude_unset=True)
def import_parcels_csv(
    file: UploadFile = File(...),
    user: dict = Depends(require_permission("permits.manage")),
):
    require_not_demo_mode("Importing parcels CSV")
    rows = read_csv_upload(read_upload_now(file, SPREADSHEET))
    added = changed = 0
    skipped = 0
    errors: list[str] = []
    with pool.connection() as conn, conn.transaction():
        for idx, r in enumerate(rows, start=2):
            pid = (r.get("parcel_id") or "").strip()
            if not pid:
                skipped += 1
                errors.append(f"Row {idx}: missing parcel_id")
                continue
            known = conn.execute("SELECT 1 FROM permit_parcels WHERE LOWER(parcel_id) = LOWER(%s)", (pid,)).fetchone()
            conn.execute(
                "INSERT INTO permit_parcels (parcel_id, address, building_name, suite_name, owner_name, lot, block, section, notes) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "ON CONFLICT (LOWER(parcel_id)) WHERE parcel_id <> '' DO UPDATE SET "
                "address = CASE WHEN EXCLUDED.address <> '' THEN EXCLUDED.address ELSE permit_parcels.address END, "
                "building_name = CASE WHEN EXCLUDED.building_name <> '' THEN EXCLUDED.building_name ELSE permit_parcels.building_name END, "
                "suite_name = CASE WHEN EXCLUDED.suite_name <> '' THEN EXCLUDED.suite_name ELSE permit_parcels.suite_name END, "
                "owner_name = CASE WHEN EXCLUDED.owner_name <> '' THEN EXCLUDED.owner_name ELSE permit_parcels.owner_name END, "
                "lot = CASE WHEN EXCLUDED.lot <> '' THEN EXCLUDED.lot ELSE permit_parcels.lot END, "
                "block = CASE WHEN EXCLUDED.block <> '' THEN EXCLUDED.block ELSE permit_parcels.block END, "
                "section = CASE WHEN EXCLUDED.section <> '' THEN EXCLUDED.section ELSE permit_parcels.section END, "
                "notes = CASE WHEN EXCLUDED.notes <> '' THEN EXCLUDED.notes ELSE permit_parcels.notes END",
                (
                    pid,
                    r.get("address", ""),
                    r.get("building_name", ""),
                    r.get("suite_name", ""),
                    r.get("owner_name", ""),
                    r.get("lot", ""),
                    r.get("block", ""),
                    r.get("section", ""),
                    r.get("notes", ""),
                ),
            )
            added, changed = (added, changed + 1) if known else (added + 1, changed)
        link_permits_to_parcels(conn)
        _ask_before_importing("parcel", added, changed, skipped)
        imported = added + changed
        record_audit(user["username"], "permits.parcels_import_csv", "permit_parcels", "csv_import", f"Imported {counted(imported, 'parcel')}, skipped {skipped}", conn=conn)
    return {"imported": imported, "skipped": skipped, "errors": errors[:25]}


@router.get("/contractors/import-template.csv", response_class=Response)
def download_contractor_import_template(_: dict = Depends(require_licensing_staff)):
    next_year = (city_today() + timedelta(days=365)).isoformat()  # the sample must import, and insurance that ended does not
    lines = [
        [
            "license_number", "business_name", "license_type", "contact_name", "email", "phone", "address",
            "license_expires_at", "insurance_expires_at", "status",
        ],
        [
            "BC-10421", "North Star Builders", "General Contractor", "Sam Lee", "bids@northstar.example", "555-0100",
            "100 Main St", next_year, next_year, "active",
        ],
    ]
    return csv_download("contractors_import_template.csv", lines, log=None)


_IMPORTED_CONTRACTOR_COLS = (
    "business_name", "license_type", "contact_name", "email", "phone", "address",
    "license_expires_at", "insurance_expires_at", "status", "license_checked",
)


def _save_contractor_row(
    conn: Conn, r: dict, lic: str, biz: str, st: str, email: str,
    lic_exp: date | None, ins_exp: date | None, username: str,
) -> bool:
    """Add or update one contractor from a spreadsheet, and record it in that contractor's history. Answers whether it is new."""
    columns = sql.SQL(", ").join(map(sql.Identifier, _IMPORTED_CONTRACTOR_COLS))
    existing = conn.execute(
        sql.SQL("SELECT id, {} FROM contractor_licenses WHERE LOWER(license_number) = LOWER(%s) FOR UPDATE").format(columns),
        (lic,),
    ).fetchone()
    refuse_approving_expired_license(
        conn,
        lic_exp or (existing["license_expires_at"] if existing else None),
        was=existing["status"] if existing else "",
        becomes=st or (existing["status"] if existing else "active"),
    )
    if not existing:
        made = returned_row(conn.execute(
            "INSERT INTO contractor_licenses "
            "(license_number, business_name, license_type, contact_name, email, phone, address, "
            " license_expires_at, insurance_expires_at, status) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
            (
                lic,
                biz,
                r.get("license_type") or "General Contractor",
                r.get("contact_name", ""),
                email,
                r.get("phone", ""),
                r.get("address", ""),
                lic_exp,
                ins_exp,
                st or "active",
            ),
        ))
        record_audit(
            username, "permits.contractor_create", "contractor_licenses", str(made["id"]), f"{lic} ({biz})", conn=conn
        )
        return True
    # A blank cell, or a column the file does not have, keeps what is stored.
    given = {
        "license_type": r.get("license_type"), "contact_name": r.get("contact_name"), "email": email, "phone": r.get("phone"),
        "address": r.get("address"), "license_expires_at": lic_exp, "insurance_expires_at": ins_exp, "status": st,
    }
    changes = {"business_name": biz, **{column: value for column, value in given.items() if value}, "license_checked": True}
    saved = save_contractor(conn, existing["id"], changes, ", ".join(_IMPORTED_CONTRACTOR_COLS))
    if st:
        follow_contractor_status(conn, existing["id"], st, actor=username)
    if any(saved[column] != existing[column] for column in _IMPORTED_CONTRACTOR_COLS):
        record_audit(
            username, "permits.contractor_update", "contractor_licenses", str(existing["id"]),
            contractor_update_summary(existing["id"], existing["status"], saved["status"]), conn=conn,
        )
    return False


@router.post("/contractors/import-csv", response_model=CsvImportOut, response_model_exclude_unset=True)
def import_contractors_csv(
    file: UploadFile = File(...),
    user: dict = Depends(require_licensing_staff),
):
    require_not_demo_mode("Importing contractors CSV")
    rows = read_csv_upload(read_upload_now(file, SPREADSHEET))
    added = changed = 0
    skipped = 0
    errors: list[str] = []
    with pool.connection() as conn, conn.transaction():
        for idx, r in enumerate(rows, start=2):
            lic = (r.get("license_number") or "").strip()
            biz = (r.get("business_name") or "").strip()
            if not lic or not biz:
                skipped += 1
                errors.append(f"Row {idx}: license_number and business_name are required")
                continue
            st = (r.get("status") or "").strip().lower()
            if st and st not in CONTRACTOR_STATUSES:
                skipped += 1
                errors.append(f"Row {idx}: invalid status '{st}', expected one of: {', '.join(CONTRACTOR_STATUSES)}")
                continue
            try:
                lic_exp, ins_exp = (
                    parse_optional_date(r.get(name), f"invalid {name} '{{value}}', expected YYYY-MM-DD")
                    for name in ("license_expires_at", "insurance_expires_at")
                )
            except Refusal as exc:
                skipped += 1
                errors.append(f"Row {idx}: {exc.detail}")
                continue
            try:
                clean_email = validate_optional_email(r.get("email", ""))
            except ValueError as exc:
                skipped += 1
                errors.append(f"Row {idx}: {exc}")
                continue
            try:
                new = _save_contractor_row(conn, r, lic, biz, st, clean_email, lic_exp, ins_exp, user["username"])
            except Refusal as exc:
                skipped += 1
                errors.append(f"Row {idx}: {error_text(exc)}")
                continue
            added, changed = (added + 1, changed) if new else (added, changed + 1)
        _ask_before_importing("contractor", added, changed, skipped)
        imported = added + changed
        record_audit(user["username"], "permits.contractors_import_csv", "contractor_licenses", "csv_import", f"Imported {counted(imported, 'contractor')}, skipped {skipped}", conn=conn)
    return {"imported": imported, "skipped": skipped, "errors": errors[:25]}


@router.get("/import-template.csv", response_class=Response)
def download_permit_import_template(_: dict = Depends(require_permission("permits.manage"))):
    lines = [
        [
            "permit_number", "permit_type_name", "permit_use_name", "applicant_name", "applicant_email",
            "applicant_phone", "property_address", "parcel_id", "project_description", "fee_amount",
            "payment_status", "status", "permit_kind", "revocation_reason",
        ],
        [
            "PRM-2024-0012", "Building Permit", "Residential Remodel", "Jane Doe", "jane@example.com", "555-0101",
            "312 Cedar Lane", "12-030-21-01", "Kitchen remodel", "$150.00", "paid", "closed", "construction", "",
        ],
    ]
    return csv_download("permits_import_template.csv", lines, log=None)


def _add_review_steps(conn: Conn, number: str, status: str) -> None:
    """An imported permit that is still under review gets the usual steps."""
    if status in UNDECIDED_PERMIT_STATUSES:
        permit_id = require_row(queries.permit_by_number(conn, number))["id"]
        seed_permit_workflow_steps(conn, permit_id, None, waits_for_applicant=status == "needs_info")


def _permit_choices(r: dict[str, str]) -> list[str]:
    """The status, payment status and kind of a past permit. A blank cell has a default; any other unknown word is refused."""
    chosen = []
    for column, blank, allowed in (
        ("status", "closed", _PAST_PERMIT_STATUSES),
        ("payment_status", "paid", STORED_PAYMENT_STATUSES),
        ("permit_kind", "construction", PERMIT_KINDS),
    ):
        value = (r.get(column) or blank).lower()
        if column == "status" and value == "draft":
            raise ValueError("status 'draft' cannot be imported: a draft is an application its applicant has not finished")
        if value not in allowed:
            raise ValueError(f"invalid {column} '{value}', expected one of: {', '.join(allowed)}")
        chosen.append(value)
    return chosen


def _revocation_reason(r: dict[str, str], status: str) -> str:
    """Why a past permit was revoked, which a revoked row must say. "" for any other row."""
    if status != "revoked":
        return ""
    reason = (r.get("revocation_reason") or "").strip()
    if not reason or len(reason) > REVOCATION_REASON_LIMIT:
        raise ValueError(f"a revoked permit needs a revocation_reason of at most {REVOCATION_REASON_LIMIT} characters")
    return reason


def _record_past_revocation(conn: Conn, number: str, reason: str, username: str) -> None:
    permit_id = require_row(queries.permit_by_number(conn, number))["id"]
    log_activity(conn, permit_id, "Revoked", username, reason)
    record_audit(
        username, "permit.status_changed", "permits", number,
        f"{number}: imported as revoked. Reason: {reason}", conn=conn,
    )


def _past_fee_cents(r: dict[str, str]) -> int | None:
    """The fee of a past permit's row. None when the cell is empty."""
    try:
        return read_listed_fee(r.get("fee_amount", "")).cents
    except ValueError:
        raise ValueError("fee_amount must be one plain figure, such as $150.00, or empty") from None


def _paid_fee_cents(r: dict[str, str], payment_status: str, fee_cents: int | None) -> int:
    """What a past permit's row says was paid: its fee, when the row is paid. 0 when nothing was.

    A blank payment status means paid only where there is a fee. A row that says "paid" must give the amount.
    """
    if payment_status != "paid":
        return 0
    if fee_cents is None and r.get("payment_status"):
        raise ValueError("a paid permit needs the amount paid as one plain figure in fee_amount, such as $150.00")
    return fee_cents or 0


def _record_past_payment(conn: Conn, number: str, cents: int, username: str) -> None:
    """The fee of a past permit and the payment of it."""
    permit_id = require_row(queries.permit_by_number(conn, number))["id"]
    for entry_type, description in (("fee", "Permit fee"), ("payment", "Payment from past records")):
        conn.execute(
            "INSERT INTO permit_fee_entries "
            "(permit_id, entry_type, description, amount_cents, recorded_by, status, paid_at) "
            "VALUES (%s, %s, %s, %s, %s, 'paid', now())",
            (permit_id, entry_type, description, cents, username),
        )


@router.post("/import-csv", response_model=CsvImportOut, response_model_exclude_unset=True)
def import_historical_permits_csv(
    file: UploadFile = File(...),
    user: dict = Depends(require_permission("permits.manage")),
):
    require_not_demo_mode("Importing historical permits CSV")
    rows = read_csv_upload(read_upload_now(file, SPREADSHEET))
    imported = 0
    skipped = 0
    errors: list[str] = []
    with pool.connection() as conn, conn.transaction():
        year = city_today(conn).year
        for idx, r in enumerate(rows, start=2):
            app_name = (r.get("applicant_name") or "").strip()
            prop_addr = (r.get("property_address") or "").strip()
            if not app_name and not prop_addr:
                skipped += 1
                errors.append(f"Row {idx}: applicant_name or property_address is required")
                continue
            raw_pnum = (r.get("permit_number") or "").strip()
            if raw_pnum:
                if any(ord(c) < 32 or c == "\x7f" for c in raw_pnum) or not _PERMIT_NUMBER_RE.match(raw_pnum):
                    skipped += 1
                    errors.append(f"Row {idx}: invalid permit_number (must be 1-64 alphanumeric/._- chars)")
                    continue
                pnum = raw_pnum
            else:
                pnum = f"PRM-HIST-{year}-{uuid.uuid4().hex[:6].upper()}"
            if queries.permit_by_number(conn, pnum):
                skipped += 1
                errors.append(f"Row {idx}: duplicate permit_number '{pnum}'")
                continue
            try:
                st, pay_st, pkind = _permit_choices(r)
                reason = _revocation_reason(r, st)
                fee_cents = _past_fee_cents(r)
                paid_cents = _paid_fee_cents(r, pay_st, fee_cents)
                if pay_st == "paid" and not paid_cents:
                    pay_st = "unpaid"
                clean_app_email = validate_optional_email(r.get("applicant_email", ""))
            except ValueError as exc:
                skipped += 1
                errors.append(f"Row {idx}: {exc}")
                continue
            # A revoked, expired or other old permit keeps no issue date: the file does not say when it was issued.
            issued_clause = sql.SQL("now()") if st in ("issued", "closed") else sql.SQL("NULL")
            conn.execute(
                sql.SQL(
                    "INSERT INTO permits "
                    "(permit_number, permit_type_name, permit_use_name, applicant_name, applicant_email, applicant_phone, "
                    " property_address, parcel_id, project_description, fee_amount_cents, payment_status, status, permit_kind, "
                    " accepted_terms, issued_at, revocation_reason) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, TRUE, {}, %s)"
                ).format(issued_clause),
                (
                    pnum,
                    r.get("permit_type_name") or "Imported Permit",
                    r.get("permit_use_name", ""),
                    app_name or "Historical Record",
                    clean_app_email,
                    r.get("applicant_phone", ""),
                    prop_addr,
                    r.get("parcel_id", ""),
                    r.get("project_description", ""),
                    fee_cents,
                    pay_st,
                    st,
                    pkind,
                    reason,
                ),
            )
            if reason:
                _record_past_revocation(conn, pnum, reason, user["username"])
            if paid_cents:
                _record_past_payment(conn, pnum, paid_cents, user["username"])
            _add_review_steps(conn, pnum, st)
            imported += 1
        link_permits_to_parcels(conn)
        _ask_before_importing("permit", imported, 0, skipped)
        record_audit(user["username"], "permits.import_csv", "permits", "csv_import", f"Imported {counted(imported, 'historical permit')}, skipped {skipped}", conn=conn)
    return {"imported": imported, "skipped": skipped, "errors": errors[:25]}
