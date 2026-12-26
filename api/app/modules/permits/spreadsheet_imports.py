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
import csv
import io
import re
import uuid
from datetime import date
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from psycopg import sql

from ...civic_time import city_today
from ...dates import parse_optional_date
from ...audit import record_audit
from ...auth.config import require_not_demo_mode
from ...auth.sessions import require_permission
from ...email_addresses import validate_optional_email
from ...field_errors import error_text
from ...db import pool
from ...money import parse_fee_cents
from ...rows import Conn, require_row, returned_row
from . import queries
from .contractors import contractor_update_summary, refuse_approving_expired_license
from .models import (
    CONTRACTOR_STATUSES,
)
from .fees import quoted_fee_for_submission
from .licensing_staff import require_licensing_staff
from .revocation import follow_contractor_status
from .schema import PERMIT_KINDS, STORED_PAYMENT_STATUSES, STORED_PERMIT_STATUSES, REVOCATION_REASON_LIMIT
from .workflow import seed_permit_workflow_steps

_PERMIT_NUMBER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
router = APIRouter()


MAX_PERMIT_CSV_ROWS = 5000
# A draft is an applicant's unfinished application. An imported permit has no applicant, so nobody could finish it,
# and the review queue does not list drafts.
_PAST_PERMIT_STATUSES = tuple(s for s in STORED_PERMIT_STATUSES if s != "draft")


def _read_csv_dict_rows(file: UploadFile) -> list[dict[str, str]]:
    raw = file.file.read(10 * 1024 * 1024 + 1)
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded CSV file is empty")
    if len(raw) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="CSV file exceeds 10 MB limit")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise HTTPException(status_code=400, detail="CSV header row is missing")
    rows: list[dict[str, str]] = []
    for row in reader:
        if len(rows) >= MAX_PERMIT_CSV_ROWS:
            raise HTTPException(
                status_code=400,
                detail=f"CSV import exceeds maximum of {MAX_PERMIT_CSV_ROWS} rows",
            )
        # DictReader puts the cells beyond the header in a list under None. Values may have shifted, so do not guess.
        if any(cell.strip() for cell in row.pop(None, [])):
            raise HTTPException(
                status_code=400,
                detail=f"Row {len(rows) + 2} has more columns than the header. Put quotes around values that contain a comma.",
            )
        rows.append({(k or "").strip().lower(): (v or "").strip() for k, v in row.items()})
    return rows


@router.get("/parcels/import-template.csv")
def download_parcel_import_template(_: dict = Depends(require_permission("permits.manage"))):
    sample = (
        "parcel_id,address,building_name,suite_name,owner_name,lot,block,section,notes\n"
        "12-030-21-01,312 Cedar Lane,,,Jane Doe,4,2,12,Single family residential\n"
    )
    return Response(
        content=sample,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="parcels_import_template.csv"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.post("/parcels/import-csv")
def import_parcels_csv(
    file: UploadFile = File(...),
    user: dict = Depends(require_permission("permits.manage")),
):
    require_not_demo_mode("Importing parcels CSV")
    rows = _read_csv_dict_rows(file)
    imported = 0
    skipped = 0
    errors: list[str] = []
    with pool.connection() as conn:
        for idx, r in enumerate(rows, start=2):
            pid = (r.get("parcel_id") or "").strip()
            if not pid:
                skipped += 1
                errors.append(f"Row {idx}: missing parcel_id")
                continue
            conn.execute(
                "INSERT INTO permit_parcels (parcel_id, address, building_name, suite_name, owner_name, lot, block, section, notes) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "ON CONFLICT (parcel_id) DO UPDATE SET "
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
            imported += 1
    record_audit(user["username"], "permits.parcels_import_csv", "permit_parcels", "csv_import", f"Imported {imported} parcel(s), skipped {skipped}")
    return {"imported": imported, "skipped": skipped, "errors": errors[:25]}


@router.get("/contractors/import-template.csv")
def download_contractor_import_template(_: dict = Depends(require_licensing_staff)):
    sample = (
        "license_number,business_name,license_type,contact_name,email,phone,address,license_expires_at,insurance_expires_at,status\n"
        "BC-10421,North Star Builders,General Contractor,Sam Lee,bids@northstar.example,555-0100,100 Main St,2027-12-31,2027-06-30,active\n"
    )
    return Response(
        content=sample,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="contractors_import_template.csv"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


_IMPORTED_CONTRACTOR_COLS = (
    "business_name", "license_type", "contact_name", "email", "phone", "address",
    "license_expires_at", "insurance_expires_at", "status", "license_checked",
)


def _save_contractor_row(
    conn: Conn, r: dict, lic: str, biz: str, st: str, email: str,
    lic_exp: date | None, ins_exp: date | None, username: str,
) -> None:
    """Add or update one contractor from a spreadsheet, and record it in that contractor's history."""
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
        return
    # A blank cell, or a column the file does not have, keeps what is stored.
    saved = returned_row(conn.execute(
        sql.SQL(
            "UPDATE contractor_licenses SET business_name = %s, "
            "license_type = COALESCE(NULLIF(%s, ''), license_type), "
            "contact_name = COALESCE(NULLIF(%s, ''), contact_name), "
            "email = COALESCE(NULLIF(%s, ''), email), "
            "phone = COALESCE(NULLIF(%s, ''), phone), "
            "address = COALESCE(NULLIF(%s, ''), address), "
            "license_expires_at = COALESCE(%s, license_expires_at), "
            "insurance_expires_at = COALESCE(%s, insurance_expires_at), "
            "status = COALESCE(NULLIF(%s, ''), status), license_checked = TRUE, updated_at = now() WHERE id = %s "
            "RETURNING {}"
        ).format(columns),
        (
            biz,
            r.get("license_type", ""),
            r.get("contact_name", ""),
            email,
            r.get("phone", ""),
            r.get("address", ""),
            lic_exp,
            ins_exp,
            st,
            existing["id"],
        ),
    ))
    if st:
        follow_contractor_status(conn, existing["id"], st, actor=username)
    if any(saved[column] != existing[column] for column in _IMPORTED_CONTRACTOR_COLS):
        record_audit(
            username, "permits.contractor_update", "contractor_licenses", str(existing["id"]),
            contractor_update_summary(existing["id"], existing["status"], saved["status"]), conn=conn,
        )


@router.post("/contractors/import-csv")
def import_contractors_csv(
    file: UploadFile = File(...),
    user: dict = Depends(require_licensing_staff),
):
    require_not_demo_mode("Importing contractors CSV")
    rows = _read_csv_dict_rows(file)
    imported = 0
    skipped = 0
    errors: list[str] = []
    with pool.connection() as conn:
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
            exp_raw = (r.get("license_expires_at") or "").strip()
            lic_exp = None
            if exp_raw:
                try:
                    lic_exp = date.fromisoformat(exp_raw)
                except ValueError:
                    skipped += 1
                    errors.append(f"Row {idx}: invalid license_expires_at '{exp_raw}'")
                    continue
            ins_raw = (r.get("insurance_expires_at") or "").strip()
            try:
                ins_exp = parse_optional_date(ins_raw)
            except HTTPException:
                skipped += 1
                errors.append(f"Row {idx}: invalid insurance_expires_at '{ins_raw}', expected YYYY-MM-DD")
                continue
            try:
                clean_email = validate_optional_email(r.get("email", ""))
            except ValueError as exc:
                skipped += 1
                errors.append(f"Row {idx}: {exc}")
                continue
            try:
                _save_contractor_row(conn, r, lic, biz, st, clean_email, lic_exp, ins_exp, user["username"])
            except HTTPException as exc:
                skipped += 1
                errors.append(f"Row {idx}: {error_text(exc)}")
                continue
            imported += 1
    record_audit(user["username"], "permits.contractors_import_csv", "contractor_licenses", "csv_import", f"Imported {imported} contractor(s), skipped {skipped}")
    return {"imported": imported, "skipped": skipped, "errors": errors[:25]}


@router.get("/import-template.csv")
def download_permit_import_template(_: dict = Depends(require_permission("permits.manage"))):
    sample = (
        "permit_number,permit_type_name,permit_use_name,applicant_name,applicant_email,applicant_phone,"
        "property_address,parcel_id,project_description,fee_amount,payment_status,status,permit_kind,revocation_reason\n"
        "PRM-2024-0012,Building Permit,Residential Remodel,Jane Doe,jane@example.com,555-0101,"
        "312 Cedar Lane,12-030-21-01,Kitchen remodel,$150.00,paid,closed,construction,\n"
    )
    return Response(
        content=sample,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="permits_import_template.csv"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


def _add_review_steps(conn: Conn, number: str, status: str, kind: str) -> None:
    """An imported permit that is still under review gets the usual steps."""
    if status in ("submitted", "under_review", "needs_info"):
        permit_id = require_row(queries.permit_by_number(conn, number))["id"]
        seed_permit_workflow_steps(conn, permit_id, None, kind, waits_for_applicant=status == "needs_info")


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
    conn.execute(
        "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) VALUES (%s, 'Revoked', %s, %s)",
        (permit_id, username, reason),
    )
    record_audit(
        username, "permit.status_changed", "permits", number,
        f"{number}: imported as revoked. Reason: {reason}", conn=conn,
    )


def _paid_fee_cents(r: dict[str, str], payment_status: str) -> int:
    """What a past permit's row says was paid: its fee, when the row is paid. 0 when nothing was.

    A blank payment status means paid only where there is a fee. A row that says "paid" must give the amount.
    """
    if payment_status != "paid":
        return 0
    fee = quoted_fee_for_submission(r.get("fee_amount", ""))
    if not fee and (r.get("payment_status") or r.get("fee_amount")):
        raise ValueError("a paid permit needs the amount paid as one plain figure in fee_amount, such as $150.00")
    return parse_fee_cents(fee)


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


@router.post("/import-csv")
def import_historical_permits_csv(
    file: UploadFile = File(...),
    user: dict = Depends(require_permission("permits.manage")),
):
    require_not_demo_mode("Importing historical permits CSV")
    rows = _read_csv_dict_rows(file)
    imported = 0
    skipped = 0
    errors: list[str] = []
    with pool.connection() as conn:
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
                paid_cents = _paid_fee_cents(r, pay_st)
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
                    " property_address, parcel_id, project_description, fee_amount, payment_status, status, permit_kind, "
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
                    r.get("fee_amount", ""),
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
            _add_review_steps(conn, pnum, st, pkind)
            imported += 1
    record_audit(user["username"], "permits.import_csv", "permits", "csv_import", f"Imported {imported} historical permit(s), skipped {skipped}")
    return {"imported": imported, "skipped": skipped, "errors": errors[:25]}
