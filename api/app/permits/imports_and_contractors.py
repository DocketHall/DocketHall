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

"""City Permitting module: public catalog, applications, documents, review, and Permit PDFs."""
"""Core permit catalog, application, review, workflow, inspection, and message routes."""
from datetime import date
import csv
import io
import logging
import os
import re
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from psycopg import sql

from ..dates import parse_optional_date
from ..civic_time import city_today
from ..agendas import _bucket, _remove_storage_objects, _storage
from ..audit import record_audit
from ..auth import has_permission, require_not_demo_mode, require_permission
from ..blog_utils import validate_optional_email
from ..db import pool
from ..integrations import send_notification_email
from ..storage import get_object_or_404, safe_inline_media_type, staged_object, validate_document_upload
from ..tenancy import tenant_object_key
from .models import *  # noqa: F401,F403
from .schema import (
    PERMIT_STATUSES,
)

MAX_PERMIT_DOC_BYTES = int(os.environ.get("MAX_PERMIT_DOC_BYTES", str(50 * 1024 * 1024)))
logger = logging.getLogger(__name__)
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
_PERMIT_NUMBER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
from .helpers import *  # noqa: F401,F403
from .helpers import (
    _CONTRACTOR_COLS,
    _attach_contractor_documents,
    _check_contractor_compliance,
    _row_to_contractor,
    _sync_contractor_active_coi,
)

router = APIRouter()



@router.get("/parcels")
def list_parcels(
    q: str = "",
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    is_mgr = has_permission(user, "permits.manage")
    like = f"%{q.strip()}%"
    with pool.connection() as conn:
        if q.strip():
            if is_mgr:
                rows = conn.execute(
                    "SELECT id, parcel_id, address, building_name, suite_name, owner_name, lot, block, section, notes, zoning_district, latitude, longitude "
                    "FROM permit_parcels "
                    "WHERE parcel_id ILIKE %s OR address ILIKE %s OR owner_name ILIKE %s OR building_name ILIKE %s "
                    "ORDER BY parcel_id ASC LIMIT 100",
                    (like, like, like, like),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT id, parcel_id, address, building_name, suite_name, owner_name, lot, block, section, notes, zoning_district, latitude, longitude "
                    "FROM permit_parcels "
                    "WHERE parcel_id ILIKE %s OR address ILIKE %s OR building_name ILIKE %s "
                    "ORDER BY parcel_id ASC LIMIT 100",
                    (like, like, like),
                ).fetchall()
        else:
            rows = conn.execute(
                "SELECT id, parcel_id, address, building_name, suite_name, owner_name, lot, block, section, notes, zoning_district, latitude, longitude "
                "FROM permit_parcels ORDER BY parcel_id ASC LIMIT 100"
            ).fetchall()
    return [
        {
            "id": r[0], "parcel_id": r[1], "address": r[2], "building_name": r[3],
            "suite_name": r[4], "owner_name": r[5] if is_mgr else "", "lot": r[6], "block": r[7],
            "section": r[8], "notes": r[9] if is_mgr else "", "zoning_district": r[10] or "",
            "latitude": r[11], "longitude": r[12],
        }
        for r in rows
    ]


@router.post("/parcels", status_code=201)
def create_or_update_parcel(body: ParcelIn, user: dict = Depends(require_permission("permits.manage"))):
    pid = body.parcel_id.strip()
    if not pid:
        raise HTTPException(status_code=400, detail="Parcel ID is required")
    cols = ("address", "building_name", "suite_name", "owner_name", "lot", "block", "section", "notes", "zoning_district", "latitude", "longitude")
    values = {c: (v.strip() if isinstance(v := getattr(body, c), str) else v) for c in cols}
    # Saving a parcel ID that already exists changes only the fields that were sent.
    sent = [c for c in cols if c in body.model_fields_set and not (c in ("latitude", "longitude") and values[c] is None)]
    updates = sql.SQL(", ").join(
        sql.SQL("{0} = EXCLUDED.{0}").format(sql.Identifier(c)) for c in (sent or ["parcel_id"])
    )
    with pool.connection() as conn:
        row = conn.execute(
            sql.SQL(
                "INSERT INTO permit_parcels (parcel_id, address, building_name, suite_name, owner_name, lot, block, section, notes, zoning_district, latitude, longitude) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "ON CONFLICT (parcel_id) DO UPDATE SET {} "
                "RETURNING id, parcel_id, address, building_name, suite_name, owner_name, lot, block, section, notes, zoning_district, latitude, longitude"
            ).format(updates),
            (pid, *(values[c] for c in cols)),
        ).fetchone()
    record_audit(user["username"], "permits.parcel_upserted", "permit_parcels", str(row[0]), f"Parcel {pid}")
    return {
        "id": row[0], "parcel_id": row[1], "address": row[2], "building_name": row[3],
        "suite_name": row[4], "owner_name": row[5], "lot": row[6], "block": row[7],
        "section": row[8], "notes": row[9], "zoning_district": row[10] or "",
        "latitude": row[11], "longitude": row[12],
    }


@router.delete("/parcels/{parcel_pk}")
def delete_parcel(
    parcel_pk: int,
    delete_surveys: bool = False,
    user: dict = Depends(require_permission("permits.manage")),
):
    require_not_demo_mode("Deleting parcels")
    orphaned_keys: list[str] = []
    with pool.connection() as conn, conn.transaction():
        if not conn.execute("SELECT id FROM permit_parcels WHERE id = %s FOR UPDATE", (parcel_pk,)).fetchone():
            raise HTTPException(status_code=404, detail="Parcel not found")
        survey_keys = [
            r[0]
            for r in conn.execute("SELECT object_key FROM property_surveys WHERE property_id = %s", (parcel_pk,)).fetchall()
        ]
        if survey_keys and not delete_surveys:
            raise HTTPException(
                status_code=409,
                detail=f"This parcel has {len(survey_keys)} survey record(s), which would be deleted with it.",
            )
        row = conn.execute("DELETE FROM permit_parcels WHERE id = %s RETURNING id, parcel_id, address", (parcel_pk,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Parcel not found")
        record_audit(
            user["username"],
            "permits.parcel_deleted",
            "permit_parcels",
            parcel_pk,
            f"Deleted parcel {row[1] or ''} ({row[2] or ''})".strip()
            + (f" and {len(survey_keys)} survey record(s)" if survey_keys else ""),
            conn=conn,
        )
        # A survey uploaded on a permit shares its stored file with the permit document, which stays.
        orphaned_keys = [
            r[0]
            for r in conn.execute(
                "SELECT k FROM unnest(%s::text[]) AS k WHERE k <> '' "
                "AND NOT EXISTS (SELECT 1 FROM permit_documents d WHERE d.object_key = k) "
                "AND NOT EXISTS (SELECT 1 FROM property_surveys s WHERE s.object_key = k)",
                (survey_keys,),
            ).fetchall()
        ]
    if orphaned_keys:
        _remove_storage_objects(orphaned_keys)
    return {"deleted": True, "id": parcel_pk}


MAX_PERMIT_CSV_ROWS = 5000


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
def download_contractor_import_template(_: dict = Depends(require_permission("permits.manage"))):
    sample = (
        "license_number,business_name,license_type,contact_name,email,phone,address,license_expires_at,status\n"
        "BC-10421,North Star Builders,General Contractor,Sam Lee,bids@northstar.example,555-0100,100 Main St,2027-12-31,active\n"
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


@router.post("/contractors/import-csv")
def import_contractors_csv(
    file: UploadFile = File(...),
    user: dict = Depends(require_permission("permits.manage")),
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
            st = (r.get("status") or "active").strip().lower()
            if st not in CONTRACTOR_STATUSES:
                st = "active"
            exp_raw = (r.get("license_expires_at") or "").strip()
            lic_exp = None
            if exp_raw:
                try:
                    lic_exp = date.fromisoformat(exp_raw)
                except ValueError:
                    skipped += 1
                    errors.append(f"Row {idx}: invalid license_expires_at '{exp_raw}'")
                    continue
            try:
                clean_email = validate_optional_email(r.get("email", ""))
            except ValueError as exc:
                skipped += 1
                errors.append(f"Row {idx}: {exc}")
                continue
            existing = conn.execute(
                "SELECT id FROM contractor_licenses WHERE LOWER(license_number) = LOWER(%s)",
                (lic,),
            ).fetchone()
            if existing:
                conn.execute(
                    "UPDATE contractor_licenses SET business_name = %s, license_type = %s, contact_name = %s, "
                    "email = %s, phone = %s, address = %s, license_expires_at = COALESCE(%s, license_expires_at), "
                    "status = %s, updated_at = now() WHERE id = %s",
                    (
                        biz,
                        r.get("license_type") or "General Contractor",
                        r.get("contact_name", ""),
                        clean_email,
                        r.get("phone", ""),
                        r.get("address", ""),
                        lic_exp,
                        st,
                        existing[0],
                    ),
                )
            else:
                conn.execute(
                    "INSERT INTO contractor_licenses "
                    "(license_number, business_name, license_type, contact_name, email, phone, address, license_expires_at, status) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                    (
                        lic,
                        biz,
                        r.get("license_type") or "General Contractor",
                        r.get("contact_name", ""),
                        clean_email,
                        r.get("phone", ""),
                        r.get("address", ""),
                        lic_exp,
                        st,
                    ),
                )
            imported += 1
    record_audit(user["username"], "permits.contractors_import_csv", "contractor_licenses", "csv_import", f"Imported {imported} contractor(s), skipped {skipped}")
    return {"imported": imported, "skipped": skipped, "errors": errors[:25]}


@router.get("/import-template.csv")
def download_permit_import_template(_: dict = Depends(require_permission("permits.manage"))):
    sample = (
        "permit_number,permit_type_name,permit_use_name,applicant_name,applicant_email,applicant_phone,"
        "property_address,parcel_id,project_description,fee_amount,payment_status,status,permit_kind\n"
        "PRM-2024-0012,Building Permit,Residential Remodel,Jane Doe,jane@example.com,555-0101,"
        "312 Cedar Lane,12-030-21-01,Kitchen remodel,$150.00,paid,closed,construction\n"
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
            dup = conn.execute("SELECT id FROM permits WHERE UPPER(permit_number) = UPPER(%s)", (pnum,)).fetchone()
            if dup:
                skipped += 1
                errors.append(f"Row {idx}: duplicate permit_number '{pnum}'")
                continue
            st = (r.get("status") or "closed").strip().lower()
            if st not in PERMIT_STATUSES:
                st = "closed"
            pay_st = (r.get("payment_status") or "paid").strip().lower()
            if pay_st not in ("unpaid", "paid", "waived"):
                pay_st = "unpaid"
            try:
                clean_app_email = validate_optional_email(r.get("applicant_email", ""))
            except ValueError as exc:
                skipped += 1
                errors.append(f"Row {idx}: {exc}")
                continue
            pkind = (r.get("permit_kind") or "construction").strip().lower()
            if pkind not in ("construction", "annual_license"):
                pkind = "construction"
            issued_clause = sql.SQL("now()") if st in ("issued", "closed") else sql.SQL("NULL")
            conn.execute(
                sql.SQL(
                    "INSERT INTO permits "
                    "(permit_number, permit_type_name, permit_use_name, applicant_name, applicant_email, applicant_phone, "
                    " property_address, parcel_id, project_description, fee_amount, payment_status, status, permit_kind, "
                    " accepted_terms, issued_at) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, TRUE, {})"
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
                ),
            )
            imported += 1
    record_audit(user["username"], "permits.import_csv", "permits", "csv_import", f"Imported {imported} historical permit(s), skipped {skipped}")
    return {"imported": imported, "skipped": skipped, "errors": errors[:25]}




@router.get("/contractors/check")
def check_contractor_license(
    license: str = "",
    contractor_id: int | None = None,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    with pool.connection() as conn:
        return _check_contractor_compliance(
            conn,
            license,
            contractor_id=contractor_id,
            include_private=has_permission(user, "permits.manage"),
        )


@router.get("/contractors")
def list_contractors(
    q: str = "",
    status: str = "",
    _: dict = Depends(require_permission("permits.manage")),
):
    ql = f"%{q.strip()}%"
    st = status.strip().lower()
    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL(
                "SELECT {} FROM contractor_licenses "
                "WHERE (%s = '' OR status = %s) "
                "AND (%s = '%%' OR license_number ILIKE %s OR business_name ILIKE %s OR contact_name ILIKE %s OR license_type ILIKE %s) "
                "ORDER BY business_name ASC, id ASC"
            ).format(sql.SQL(_CONTRACTOR_COLS)),
            (st, st, ql, ql, ql, ql, ql),
        ).fetchall()
        today = city_today(conn)
        items = [_row_to_contractor(r, today) for r in rows]
        _attach_contractor_documents(conn, items)
    return items


@router.get("/contractors/registered")
def list_registered_contractors(
    q: str = "",
    _: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    """Lightweight directory of active registered contractors (including whether COI is on file) for permit applications."""
    ql = f"%{q.strip()}%"
    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL(
                "SELECT {} FROM contractor_licenses "
                "WHERE status = 'active' "
                "AND (%s = '%%' OR license_number ILIKE %s OR business_name ILIKE %s) "
                "ORDER BY business_name ASC, id ASC LIMIT 200"
            ).format(sql.SQL(_CONTRACTOR_COLS)),
            (ql, ql, ql),
        ).fetchall()
    today = city_today()
    out = []
    for r in rows:
        c = _row_to_contractor(r, today)
        out.append({
            "id": c["id"],
            "license_number": c["license_number"],
            "business_name": c["business_name"],
            "license_type": c["license_type"],
            "coi_on_file": c["coi_on_file"],
            "compliant": c["compliant"],
        })
    return out


def _find_user_contractor_row(conn, user: dict, *, for_update: bool = False):
    """Look up the contractor_licenses row linked to `user` (by user_id, or by verified email)."""
    lock = " FOR UPDATE" if for_update else ""
    row = conn.execute(
        sql.SQL(f"SELECT {{}} FROM contractor_licenses WHERE user_id = %s LIMIT 1{lock}").format(sql.SQL(_CONTRACTOR_COLS)),
        (user["id"],),
    ).fetchone()
    if row:
        return row
    u_email = (user.get("email") or "").strip()
    if u_email and user.get("email_verified"):
        row = conn.execute(
            sql.SQL(
                f"SELECT {{}} FROM contractor_licenses "
                f"WHERE user_id IS NULL AND LOWER(email) = LOWER(%s) "
                f"ORDER BY id ASC LIMIT 1{lock}"
            ).format(sql.SQL(_CONTRACTOR_COLS)),
            (u_email,),
        ).fetchone()
        if row:
            conn.execute(
                "UPDATE contractor_licenses SET user_id = %s, updated_at = now() WHERE id = %s",
                (user["id"], row[0]),
            )
            return row
    return None


@router.get("/contractors/mine")
def get_my_contractor_profile(user: dict = Depends(require_permission("permits.submit", "permits.manage"))):
    """Return the signed-in user's linked contractor registration, if any."""
    with pool.connection() as conn, conn.transaction():
        row = _find_user_contractor_row(conn, user)
        if not row:
            return {"contractor": None}
        c = _row_to_contractor(row, city_today(conn))
        if not has_permission(user, "permits.manage"):
            c["notes"] = ""
        _attach_contractor_documents(conn, [c])
        return {"contractor": c}


@router.post("/contractors/mine", status_code=201)
def self_register_contractor(
    body: ContractorSelfRegisterIn,
    request: Request,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    """Allow a contractor account to submit a new contractor registration (pending staff approval)."""
    require_not_demo_mode("Registering contractor profiles")
    lic = body.license_number.strip()
    biz = body.business_name.strip()
    if not lic or not biz:
        raise HTTPException(status_code=400, detail="License number and business name are required")
    lic_exp = parse_optional_date(body.license_expires_at, "License expiration date must be YYYY-MM-DD")
    ins_exp = parse_optional_date(body.insurance_expires_at, "Insurance expiration date must be YYYY-MM-DD")
    bond_exp = parse_optional_date(body.bond_expires_at, "Bond expiration date must be YYYY-MM-DD")

    from psycopg.errors import UniqueViolation

    with pool.connection() as conn, conn.transaction():
        existing = _find_user_contractor_row(conn, user)
        if existing:
            raise HTTPException(status_code=409, detail="Your account already has a contractor registration")
        dup = conn.execute(
            "SELECT id FROM contractor_licenses WHERE LOWER(license_number) = LOWER(%s)",
            (lic,),
        ).fetchone()
        if dup:
            raise HTTPException(status_code=409, detail=f"Contractor license '{lic}' is already registered")
        try:
            row = conn.execute(
                sql.SQL(
                    "INSERT INTO contractor_licenses "
                    "(license_number, business_name, license_type, contact_name, email, phone, address, "
                    " license_expires_at, insurance_carrier, insurance_policy_no, insurance_expires_at, "
                    " bond_amount, bond_expires_at, status, user_id) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'pending', %s) "
                    "RETURNING {}"
                ).format(sql.SQL(_CONTRACTOR_COLS)),
                (
                    lic, biz, body.license_type.strip() or "General Contractor",
                    body.contact_name.strip(), (body.email or user.get("email") or "").strip(),
                    body.phone.strip(), body.address.strip(),
                    lic_exp, body.insurance_carrier.strip(), body.insurance_policy_no.strip(), ins_exp,
                    body.bond_amount.strip(), bond_exp, user["id"],
                ),
            ).fetchone()
        except UniqueViolation as exc:
            raise HTTPException(status_code=409, detail=f"Contractor license '{lic}' is already registered") from exc
        c = _row_to_contractor(row, city_today(conn))
        _attach_contractor_documents(conn, [c])
        record_audit(user["username"], "permits.contractor_self_register", "contractor_licenses", str(c["id"]), f"{lic} ({biz})", conn=conn)
        send_notification_email(
            "permits_submitted",
            f"[DocketHall] New Contractor Registration Pending Review: {biz}",
            f"Contractor {biz} (License {lic}) was submitted by {user['username']} and is pending staff approval.",
            link_path="/app#contractors",
            request=request,
            conn=conn,
        )
    return {"contractor": c}


@router.patch("/contractors/mine")
def update_my_contractor_profile(
    body: ContractorSelfPatchIn,
    request: Request,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    """Allow a contractor to update their registration; compliance-sensitive changes move status to pending."""
    require_not_demo_mode("Updating contractor profiles")
    with pool.connection() as conn, conn.transaction():
        cur = _find_user_contractor_row(conn, user, for_update=True)
        if not cur:
            raise HTTPException(status_code=404, detail="No contractor registration linked to your account")
        cur_status = (cur[14] or "").strip().lower()
        if cur_status in ("revoked", "suspended"):
            raise HTTPException(
                status_code=403,
                detail=f"Your contractor registration is {cur_status} and cannot be modified online; please contact City Hall for reinstatement.",
            )
        lic_exp = parse_optional_date(body.license_expires_at, "License expiration date must be YYYY-MM-DD") if body.license_expires_at is not None else cur[8]
        ins_exp = parse_optional_date(body.insurance_expires_at, "Insurance expiration date must be YYYY-MM-DD") if body.insurance_expires_at is not None else cur[11]
        bond_exp = parse_optional_date(body.bond_expires_at, "Bond expiration date must be YYYY-MM-DD") if body.bond_expires_at is not None else cur[13]
        compliance_changed = any([
            body.license_number is not None and body.license_number.strip() != (cur[1] or ""),
            body.business_name is not None and body.business_name.strip() != (cur[2] or ""),
            body.license_type is not None and body.license_type.strip() != (cur[3] or ""),
            body.license_expires_at is not None and lic_exp != cur[8],
            body.insurance_carrier is not None and body.insurance_carrier.strip() != (cur[9] or ""),
            body.insurance_policy_no is not None and body.insurance_policy_no.strip() != (cur[10] or ""),
            body.insurance_expires_at is not None and ins_exp != cur[11],
            body.bond_amount is not None and body.bond_amount.strip() != (cur[12] or ""),
            body.bond_expires_at is not None and bond_exp != cur[13],
        ])
        next_status = "pending" if compliance_changed else cur[14]
        try:
            row = conn.execute(
                sql.SQL(
                    "UPDATE contractor_licenses SET "
                    "license_number = COALESCE(%s, license_number), "
                    "business_name = COALESCE(%s, business_name), "
                    "license_type = COALESCE(%s, license_type), "
                    "contact_name = COALESCE(%s, contact_name), "
                    "email = COALESCE(%s, email), "
                    "phone = COALESCE(%s, phone), "
                    "address = COALESCE(%s, address), "
                    "license_expires_at = %s, "
                    "insurance_carrier = COALESCE(%s, insurance_carrier), "
                    "insurance_policy_no = COALESCE(%s, insurance_policy_no), "
                    "insurance_expires_at = %s, "
                    "bond_amount = COALESCE(%s, bond_amount), "
                    "bond_expires_at = %s, "
                    "status = %s, "
                    "updated_at = now() "
                    "WHERE id = %s "
                    "RETURNING {}"
                ).format(sql.SQL(_CONTRACTOR_COLS)),
                (
                    body.license_number.strip() if body.license_number is not None else None,
                    body.business_name.strip() if body.business_name is not None else None,
                    body.license_type.strip() if body.license_type is not None else None,
                    body.contact_name.strip() if body.contact_name is not None else None,
                    body.email.strip() if body.email is not None else None,
                    body.phone.strip() if body.phone is not None else None,
                    body.address.strip() if body.address is not None else None,
                    lic_exp,
                    body.insurance_carrier.strip() if body.insurance_carrier is not None else None,
                    body.insurance_policy_no.strip() if body.insurance_policy_no is not None else None,
                    ins_exp,
                    body.bond_amount.strip() if body.bond_amount is not None else None,
                    bond_exp,
                    next_status,
                    cur[0],
                ),
            ).fetchone()
        except Exception as exc:
            if "unique" in str(exc).lower():
                raise HTTPException(status_code=409, detail="That license number is already registered") from exc
            raise
        c = _row_to_contractor(row, city_today(conn))
        if not has_permission(user, "permits.manage"):
            c["notes"] = ""
        _attach_contractor_documents(conn, [c])
        record_audit(user["username"], "permits.contractor_self_update", "contractor_licenses", str(c["id"]), f"{c['license_number']} (status={next_status})", conn=conn)
        if compliance_changed:
            from ..rate_limit import is_rate_limiting_enabled, rate_limiter
            from ..tenancy import get_current_tenant_slug

            can_email = True
            if is_rate_limiting_enabled():
                tenant = (get_current_tenant_slug() or "default").lower().strip()
                can_email, _, _ = rate_limiter.check("contractor_coi_email", f"{tenant}:{c['id']}", 2, 3600)
            if can_email:
                send_notification_email(
                    "permits_submitted",
                    f"[DocketHall] Contractor Registration Updated (Pending Review): {c['business_name']}",
                    f"Contractor {c['business_name']} ({c['license_number']}) updated license/insurance details and is pending review.",
                    link_path="/app#contractors",
                    request=request,
                    conn=conn,
                )
    return {"contractor": c}


MAX_SELF_CONTRACTOR_DOCS = 20


@router.post("/contractors/mine/coi", status_code=201)
async def upload_my_contractor_coi(
    request: Request,
    file: UploadFile = File(...),
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    """Allow a contractor to upload an updated Certificate of Insurance (sets status to pending for verification)."""
    # audit-exempt: _store_contractor_coi_doc calls record_audit()
    require_not_demo_mode("Uploading contractor COI")
    def _find_contractor_preflight() -> int:
        with pool.connection() as conn, conn.transaction():
            cur = _find_user_contractor_row(conn, user)
            if not cur:
                raise HTTPException(status_code=404, detail="No contractor registration linked to your account")
            cur_status = (cur[14] or "").strip().lower()
            if cur_status in ("revoked", "suspended"):
                raise HTTPException(
                    status_code=403,
                    detail=f"Your contractor registration is {cur_status} and cannot be updated online; please contact City Hall for reinstatement.",
                )
            cid_val = cur[0]
            doc_cnt = conn.execute(
                "SELECT COUNT(*) FROM contractor_documents WHERE contractor_id = %s",
                (cid_val,),
            ).fetchone()[0]
            if doc_cnt >= MAX_SELF_CONTRACTOR_DOCS:
                raise HTTPException(
                    status_code=400,
                    detail=f"Maximum of {MAX_SELF_CONTRACTOR_DOCS} uploaded documents per contractor reached",
                )
            return cid_val

    cid = await run_in_threadpool(_find_contractor_preflight)
    c = await _store_contractor_coi_doc(
        cid,
        file,
        "Certificate of Insurance",
        True,
        user,
        max_docs=MAX_SELF_CONTRACTOR_DOCS,
        set_pending_status=True,
        reject_suspended=True,
    )
    if not has_permission(user, "permits.manage"):
        c["notes"] = ""
    from ..rate_limit import is_rate_limiting_enabled, rate_limiter
    from ..tenancy import get_current_tenant_slug

    can_email = True
    if is_rate_limiting_enabled():
        tenant = (get_current_tenant_slug() or "default").lower().strip()
        can_email, _, _ = rate_limiter.check("contractor_coi_email", f"{tenant}:{cid}", 2, 3600)
    if can_email:
        await run_in_threadpool(
            send_notification_email,
            "permits_submitted",
            f"[DocketHall] Contractor COI Uploaded (Pending Review): {c['business_name']}",
            f"Contractor {c['business_name']} ({c['license_number']}) uploaded a new Certificate of Insurance for verification.",
            link_path="/app#contractors",
            request=request,
        )
    return {"contractor": c}


@router.get("/contractors/{contractor_id}/permits")
def list_contractor_permits(
    contractor_id: int,
    _: dict = Depends(require_permission("permits.manage")),
):
    """Return permits linked to a contractor registration."""
    with pool.connection() as conn:
        c_row = conn.execute(
            "SELECT id, license_number FROM contractor_licenses WHERE id = %s",
            (contractor_id,),
        ).fetchone()
        if not c_row:
            raise HTTPException(status_code=404, detail="Contractor not found")
        lic = (c_row[1] or "").strip()
        rows = conn.execute(
            "SELECT id, permit_number, permit_type_name, property_address, status, created_at "
            "FROM permits "
            "WHERE contractor_id = %s OR (contractor_id IS NULL AND %s <> '' AND LOWER(contractor_license) = LOWER(%s)) "
            "ORDER BY created_at DESC LIMIT 50",
            (contractor_id, lic, lic),
        ).fetchall()
    return [
        {
            "id": r[0],
            "permit_number": r[1],
            "permit_type_name": r[2],
            "property_address": r[3],
            "status": r[4],
            "created_at": r[5].isoformat() if r[5] else None,
        }
        for r in rows
    ]


@router.post("/contractors", status_code=201)
def create_contractor(body: ContractorIn, user: dict = Depends(require_permission("permits.manage"))):
    lic = body.license_number.strip()
    biz = body.business_name.strip()
    if not lic or not biz:
        raise HTTPException(status_code=400, detail="License number and business name are required")
    status = body.status.strip().lower()
    if status not in CONTRACTOR_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid contractor status")
    lic_exp = parse_optional_date(body.license_expires_at, "License expiration date must be YYYY-MM-DD")
    ins_exp = parse_optional_date(body.insurance_expires_at, "Insurance expiration date must be YYYY-MM-DD")
    bond_exp = parse_optional_date(body.bond_expires_at, "Bond expiration date must be YYYY-MM-DD")
    from psycopg.errors import UniqueViolation

    with pool.connection() as conn:
        exists = conn.execute(
            "SELECT id FROM contractor_licenses WHERE LOWER(license_number) = LOWER(%s)",
            (lic,),
        ).fetchone()
        if exists:
            raise HTTPException(status_code=409, detail=f"License number {lic} already exists")
        try:
            row = conn.execute(
                "INSERT INTO contractor_licenses "
                "(license_number, business_name, license_type, contact_name, email, phone, address, "
                " license_expires_at, insurance_carrier, insurance_policy_no, insurance_expires_at, "
                " bond_amount, bond_expires_at, status, notes) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                f"RETURNING {_CONTRACTOR_COLS}",
                (
                    lic,
                    biz,
                    body.license_type.strip() or "General Contractor",
                    body.contact_name.strip(),
                    body.email.strip(),
                    body.phone.strip(),
                    body.address.strip(),
                    lic_exp,
                    body.insurance_carrier.strip(),
                    body.insurance_policy_no.strip(),
                    ins_exp,
                    body.bond_amount.strip(),
                    bond_exp,
                    status,
                    body.notes.strip(),
                ),
            ).fetchone()
        except UniqueViolation as exc:
            raise HTTPException(status_code=409, detail=f"License number {lic} already exists") from exc
    record_audit(user["username"], "permits.contractor_create", "contractor_licenses", str(row[0]), f"{lic} ({biz})")
    return _row_to_contractor(row, city_today())


@router.patch("/contractors/{contractor_id}")
def update_contractor(
    contractor_id: int,
    body: ContractorPatch,
    user: dict = Depends(require_permission("permits.manage")),
):
    from psycopg.errors import UniqueViolation
    if body.status is not None and body.status.strip().lower() not in CONTRACTOR_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid contractor status")
    with pool.connection() as conn, conn.transaction():
        cur = conn.execute(
            sql.SQL("SELECT {} FROM contractor_licenses WHERE id = %s FOR UPDATE").format(sql.SQL(_CONTRACTOR_COLS)),
            (contractor_id,),
        ).fetchone()
        if not cur:
            raise HTTPException(status_code=404, detail="Contractor license not found")
        lic_exp = parse_optional_date(body.license_expires_at, "License expiration date must be YYYY-MM-DD") if body.license_expires_at is not None else cur[8]
        ins_exp = parse_optional_date(body.insurance_expires_at, "Insurance expiration date must be YYYY-MM-DD") if body.insurance_expires_at is not None else cur[11]
        bond_exp = parse_optional_date(body.bond_expires_at, "Bond expiration date must be YYYY-MM-DD") if body.bond_expires_at is not None else cur[13]
        try:
            row = conn.execute(
                "UPDATE contractor_licenses SET "
                "license_number = COALESCE(%s, license_number), "
                "business_name = COALESCE(%s, business_name), "
                "license_type = COALESCE(%s, license_type), "
                "contact_name = COALESCE(%s, contact_name), "
                "email = COALESCE(%s, email), "
                "phone = COALESCE(%s, phone), "
                "address = COALESCE(%s, address), "
                "license_expires_at = %s, "
                "insurance_carrier = COALESCE(%s, insurance_carrier), "
                "insurance_policy_no = COALESCE(%s, insurance_policy_no), "
                "insurance_expires_at = %s, "
                "bond_amount = COALESCE(%s, bond_amount), "
                "bond_expires_at = %s, "
                "status = COALESCE(%s, status), "
                "notes = COALESCE(%s, notes), "
                "updated_at = now() "
                "WHERE id = %s "
                f"RETURNING {_CONTRACTOR_COLS}",
                (
                    body.license_number.strip() if body.license_number is not None else None,
                    body.business_name.strip() if body.business_name is not None else None,
                    body.license_type.strip() if body.license_type is not None else None,
                    body.contact_name.strip() if body.contact_name is not None else None,
                    body.email.strip() if body.email is not None else None,
                    body.phone.strip() if body.phone is not None else None,
                    body.address.strip() if body.address is not None else None,
                    lic_exp,
                    body.insurance_carrier.strip() if body.insurance_carrier is not None else None,
                    body.insurance_policy_no.strip() if body.insurance_policy_no is not None else None,
                    ins_exp,
                    body.bond_amount.strip() if body.bond_amount is not None else None,
                    bond_exp,
                    body.status.strip().lower() if body.status is not None else None,
                    body.notes.strip() if body.notes is not None else None,
                    contractor_id,
                ),
            ).fetchone()
        except UniqueViolation:
            raise HTTPException(status_code=409, detail="Contractor license number already exists") from None
        record_audit(user["username"], "permits.contractor_update", "contractor_licenses", str(contractor_id), f"Updated contractor #{contractor_id}", conn=conn)
    return _row_to_contractor(row, city_today())


@router.delete("/contractors/{contractor_id}")
def delete_contractor(contractor_id: int, user: dict = Depends(require_permission("permits.manage"))):
    require_not_demo_mode("Deleting contractors")
    with pool.connection() as conn, conn.transaction():
        lic_row = conn.execute(
            "SELECT coi_object_key FROM contractor_licenses WHERE id = %s FOR UPDATE",
            (contractor_id,),
        ).fetchone()
        if not lic_row:
            raise HTTPException(status_code=404, detail="Contractor license not found")
        doc_keys = [
            r[0]
            for r in conn.execute(
                "SELECT object_key FROM contractor_documents WHERE contractor_id = %s AND object_key <> '' FOR UPDATE",
                (contractor_id,),
            ).fetchall()
        ]
        keys = ([lic_row[0]] if lic_row[0] else []) + doc_keys
        row = conn.execute(
            "DELETE FROM contractor_licenses WHERE id = %s RETURNING id, license_number, business_name",
            (contractor_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Contractor license not found")
    if keys:
        _remove_storage_objects(keys)
    record_audit(user["username"], "permits.contractor_delete", "contractor_licenses", str(contractor_id), f"Deleted {row[1]} ({row[2]})")
    return {"deleted": True, "id": contractor_id}


async def _store_contractor_coi_doc(  # noqa: C901
    contractor_id: int,
    file: UploadFile,
    doc_category: str,
    supersede_existing: bool,
    user: dict,
    *,
    max_docs: int | None = None,
    set_pending_status: bool = False,
    reject_suspended: bool = False,
) -> dict:
    require_not_demo_mode("Uploading contractor documents")
    data = await file.read(MAX_PERMIT_DOC_BYTES + 1)
    if not data:
        raise HTTPException(status_code=400, detail="Empty file")
    if len(data) > MAX_PERMIT_DOC_BYTES:
        raise HTTPException(status_code=413, detail=f"File exceeds {MAX_PERMIT_DOC_BYTES // (1024 * 1024)} MB limit")
    orig_name = os.path.basename(file.filename or "coi.pdf")
    safe_name = _SAFE_FILENAME_RE.sub("_", orig_name) or "coi.pdf"
    ctype = validate_document_upload(orig_name, data)
    obj_key = tenant_object_key(f"contractors/{contractor_id}/{uuid.uuid4().hex[:12]}_{safe_name}")

    def _persist() -> dict:
        with pool.connection() as conn:
            exists = conn.execute("SELECT id FROM contractor_licenses WHERE id = %s", (contractor_id,)).fetchone()
            if not exists:
                raise HTTPException(status_code=404, detail="Contractor license not found")

        client = _storage()
        with staged_object(client, _bucket(), obj_key, io.BytesIO(data), length=len(data), content_type=ctype):  # noqa: SIM117
            with pool.connection() as conn, conn.transaction():
                locked = conn.execute(
                    "SELECT status FROM contractor_licenses WHERE id = %s FOR UPDATE",
                    (contractor_id,),
                ).fetchone()
                if not locked:
                    raise HTTPException(status_code=404, detail="Contractor license not found")
                locked_status = (locked[0] or "").strip().lower()
                if reject_suspended and locked_status in ("revoked", "suspended"):
                    raise HTTPException(
                        status_code=403,
                        detail=f"Your contractor registration is {locked_status} and cannot be updated online; please contact City Hall for reinstatement.",
                    )
                if max_docs is not None:
                    doc_cnt = conn.execute(
                        "SELECT COUNT(*) FROM contractor_documents WHERE contractor_id = %s",
                        (contractor_id,),
                    ).fetchone()[0]
                    if doc_cnt >= max_docs:
                        raise HTTPException(
                            status_code=400,
                            detail=f"Maximum of {max_docs} uploaded documents per contractor reached",
                        )
                max_round = conn.execute(
                    "SELECT COALESCE(MAX(revision_round), 0) FROM contractor_documents WHERE contractor_id = %s AND doc_category = %s",
                    (contractor_id, doc_category),
                ).fetchone()[0]
                next_round = int(max_round or 0) + 1
                if supersede_existing:
                    conn.execute(
                        "UPDATE contractor_documents SET is_superseded = TRUE "
                        "WHERE contractor_id = %s AND doc_category = %s AND COALESCE(is_superseded, FALSE) = FALSE",
                        (contractor_id, doc_category),
                    )
                conn.execute(
                    "INSERT INTO contractor_documents "
                    "(contractor_id, doc_category, title, filename, content_type, size_bytes, object_key, uploaded_by, revision_round, is_superseded) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, FALSE)",
                    (contractor_id, doc_category, orig_name, orig_name, ctype, len(data), obj_key, user["username"], next_round),
                )
                _sync_contractor_active_coi(conn, contractor_id)
                if set_pending_status:
                    row = conn.execute(
                        sql.SQL(
                            "UPDATE contractor_licenses SET status = 'pending', updated_at = now() "
                            "WHERE id = %s RETURNING {}"
                        ).format(sql.SQL(_CONTRACTOR_COLS)),
                        (contractor_id,),
                    ).fetchone()
                else:
                    row = conn.execute(
                        sql.SQL("SELECT {} FROM contractor_licenses WHERE id = %s").format(sql.SQL(_CONTRACTOR_COLS)),
                        (contractor_id,),
                    ).fetchone()
                c = _row_to_contractor(row, city_today(conn))
                _attach_contractor_documents(conn, [c])
                record_audit(user["username"], "permits.contractor_coi_upload", "contractor_licenses", str(contractor_id), f"Contractor #{contractor_id}: {orig_name} (v{next_round})", conn=conn)
        return c

    return await run_in_threadpool(_persist)


@router.post("/contractors/{contractor_id}/coi", status_code=201)
async def upload_contractor_coi(
    contractor_id: int,
    file: UploadFile = File(...),
    supersede_existing: bool = Form(True),
    user: dict = Depends(require_permission("permits.manage")),
):
    require_not_demo_mode("Uploading contractor COI")
    # audit-exempt: _store_contractor_coi_doc calls record_audit()
    return await _store_contractor_coi_doc(contractor_id, file, "Certificate of Insurance", supersede_existing, user)


@router.post("/contractors/{contractor_id}/documents", status_code=201)
async def upload_contractor_document(
    contractor_id: int,
    file: UploadFile = File(...),
    doc_category: str = Form("Certificate of Insurance", max_length=120),
    supersede_existing: bool = Form(True),
    user: dict = Depends(require_permission("permits.manage")),
):
    require_not_demo_mode("Uploading contractor documents")
    # audit-exempt: _store_contractor_coi_doc calls record_audit()
    return await _store_contractor_coi_doc(
        contractor_id, file, doc_category.strip() or "Certificate of Insurance", supersede_existing, user
    )


@router.get("/contractors/{contractor_id}/documents/{doc_id}/download")
def download_contractor_document(
    contractor_id: int,
    doc_id: int,
    _: dict = Depends(require_permission("permits.manage")),
):
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT filename, content_type, object_key FROM contractor_documents WHERE id = %s AND contractor_id = %s",
            (doc_id, contractor_id),
        ).fetchone()
    if not row or not row[2]:
        raise HTTPException(status_code=404, detail="Contractor document not found")
    from ..storage import read_object_limited
    obj = get_object_or_404(_bucket(), row[2], detail="Document file not found in storage")
    try:
        content = read_object_limited(obj, 50 * 1024 * 1024, detail="Document exceeds size limit")
    finally:
        obj.close()
        obj.release_conn()
    safe = _SAFE_FILENAME_RE.sub("_", row[0] or "coi.pdf")
    media_type, disp = safe_inline_media_type(content, row[1])
    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'{disp}; filename="{safe}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.patch("/contractors/{contractor_id}/documents/{doc_id}/supersede")
def toggle_contractor_document_superseded(
    contractor_id: int,
    doc_id: int,
    user: dict = Depends(require_permission("permits.manage")),
):
    with pool.connection() as conn, conn.transaction():
        if not conn.execute("SELECT id FROM contractor_licenses WHERE id = %s FOR UPDATE", (contractor_id,)).fetchone():
            raise HTTPException(status_code=404, detail="Contractor license not found")
        row = conn.execute(
            "UPDATE contractor_documents SET is_superseded = NOT is_superseded "
            "WHERE id = %s AND contractor_id = %s RETURNING id, filename, is_superseded",
            (doc_id, contractor_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Contractor document not found")
        _sync_contractor_active_coi(conn, contractor_id)
        crow = conn.execute(
            sql.SQL("SELECT {} FROM contractor_licenses WHERE id = %s").format(sql.SQL(_CONTRACTOR_COLS)),
            (contractor_id,),
        ).fetchone()
        c = _row_to_contractor(crow, city_today(conn))
        _attach_contractor_documents(conn, [c])
        record_audit(user["username"], "permits.contractor_coi_supersede", "contractor_licenses", str(contractor_id), f"Contractor #{contractor_id} {row[1]} -> superseded={row[2]}", conn=conn)
    return c


@router.delete("/contractors/{contractor_id}/documents/{doc_id}")
def delete_contractor_document(
    contractor_id: int,
    doc_id: int,
    user: dict = Depends(require_permission("permits.manage")),
):
    require_not_demo_mode("Deleting contractor documents")
    with pool.connection() as conn, conn.transaction():
        if not conn.execute("SELECT id FROM contractor_licenses WHERE id = %s FOR UPDATE", (contractor_id,)).fetchone():
            raise HTTPException(status_code=404, detail="Contractor license not found")
        row = conn.execute(
            "DELETE FROM contractor_documents WHERE id = %s AND contractor_id = %s RETURNING object_key, filename",
            (doc_id, contractor_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Contractor document not found")
        _sync_contractor_active_coi(conn, contractor_id)
        crow = conn.execute(
            sql.SQL("SELECT {} FROM contractor_licenses WHERE id = %s").format(sql.SQL(_CONTRACTOR_COLS)),
            (contractor_id,),
        ).fetchone()
        c = _row_to_contractor(crow, city_today(conn))
        _attach_contractor_documents(conn, [c])
    if row[0]:
        _remove_storage_objects([row[0]])
    record_audit(user["username"], "permits.contractor_coi_delete", "contractor_licenses", str(contractor_id), f"Deleted {row[1]} from contractor #{contractor_id}")
    return c


@router.get("/contractors/{contractor_id}/coi/download")
def download_contractor_coi(
    contractor_id: int,
    _: dict = Depends(require_permission("permits.manage")),
):
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT coi_filename, coi_content_type, coi_object_key FROM contractor_licenses WHERE id = %s",
            (contractor_id,),
        ).fetchone()
    if not row or not row[2]:
        raise HTTPException(status_code=404, detail="Certificate of Insurance not on file for this contractor")
    from ..storage import read_object_limited
    obj = get_object_or_404(_bucket(), row[2], detail="COI file not found in storage")
    try:
        content = read_object_limited(obj, 50 * 1024 * 1024, detail="COI file exceeds size limit")
    finally:
        obj.close()
        obj.release_conn()
    safe = _SAFE_FILENAME_RE.sub("_", row[0] or "coi.pdf")
    media_type, disp = safe_inline_media_type(content, row[1])
    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'{disp}; filename="{safe}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.delete("/contractors/{contractor_id}/coi")
def delete_contractor_coi(
    contractor_id: int,
    user: dict = Depends(require_permission("permits.manage")),
):
    require_not_demo_mode("Deleting contractor certificates of insurance")
    with pool.connection() as conn, conn.transaction():
        cur = conn.execute(
            "SELECT coi_object_key FROM contractor_licenses WHERE id = %s FOR UPDATE",
            (contractor_id,),
        ).fetchone()
        if not cur:
            raise HTTPException(status_code=404, detail="Contractor license not found")
        old_key = cur[0] or ""
        if old_key:
            conn.execute(
                "DELETE FROM contractor_documents WHERE contractor_id = %s AND object_key = %s",
                (contractor_id, old_key),
            )
        conn.execute(
            "UPDATE contractor_documents SET is_superseded = TRUE "
            "WHERE contractor_id = %s AND doc_category IN ('COI', 'Certificate of Insurance') AND is_superseded = FALSE",
            (contractor_id,),
        )
        row = conn.execute(
            sql.SQL(
                "UPDATE contractor_licenses SET "
                "coi_filename = '', coi_content_type = '', coi_size_bytes = 0, coi_object_key = '', updated_at = now() "
                "WHERE id = %s RETURNING {}"
            ).format(sql.SQL(_CONTRACTOR_COLS)),
            (contractor_id,),
        ).fetchone()
        c = _row_to_contractor(row, city_today(conn))
        _attach_contractor_documents(conn, [c])
        record_audit(user["username"], "permits.contractor_coi_delete", "contractor_licenses", str(contractor_id), f"Removed COI for contractor #{contractor_id}", conn=conn)
    if old_key:
        _remove_storage_objects([old_key])
    return c




# ------------------------------------------------------------------ staff endpoints
