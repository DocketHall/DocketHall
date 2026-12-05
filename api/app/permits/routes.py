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
from datetime import date, datetime, timedelta, timezone
import csv
import hashlib
import io
import json
import logging
import os
import re
from typing import Any, Literal
import uuid
from xml.sax.saxutils import escape as _xml_escape

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from ..agendas import _bucket, _remove_storage_objects, _storage
from ..audit import record_audit
from ..auth import has_permission, require_permission
from ..csv_utils import safe_csv_writer
from ..db import pool
from ..integrations import send_direct_email, send_notification_email
from ..registry import require_public_card_enabled
from ..tenancy import tenant_object_key
from .models import *  # noqa: F401,F403
from .models import (
    _clean_checklist,
    _clean_custom_data,
    _clean_custom_fields,
    _clean_required_fields,
    _default_checklist_for,
    _validate_custom_data,
)
from .schema import (
    INSPECTION_RESULTS,
    PAYMENT_STATUSES,
    PERMIT_STATUSES,
    WORKFLOW_STATUSES,
    _DEFAULT_PORTAL_SETTINGS,
)

MAX_PERMIT_DOC_BYTES = int(os.environ.get("MAX_PERMIT_DOC_BYTES", str(50 * 1024 * 1024)))
logger = logging.getLogger(__name__)
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
from .helpers import *  # noqa: F401,F403
from .helpers import (
    _CONTRACTOR_COLS,
    _PERMIT_COLS,
    _check_contractor_compliance,
    _check_permit_access,
    _compute_statutory_clock,
    _get_permit_or_404,
    _hydrate_permits,
    _load_catalog,
    _load_settings,
    _notify_permit_staff,
    _parse_optional_date,
    _resolve_applicant_email,
    _row_to_contractor,
)

router = APIRouter()

# ------------------------------------------------------------------ catalog
@router.get("/catalog")
def get_authenticated_catalog(_: dict = Depends(require_permission("permits.submit", "permits.manage"))):
    with pool.connection() as conn:
        return _load_catalog(conn, active_only=True)


@router.get("/public/catalog", dependencies=[Depends(require_public_card_enabled("permits"))])
def get_public_catalog():
    with pool.connection() as conn:
        return _load_catalog(conn, active_only=True)


@router.get("/public/lookup", dependencies=[Depends(require_public_card_enabled("permits"))])
def public_permit_lookup(q: str = ""):
    term = q.strip()
    if len(term) < 2:
        return []
    like = f"%{term}%"
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT permit_number, permit_type_name, permit_use_name, property_address, status, created_at, issued_at "
            "FROM permits "
            "WHERE permit_number ILIKE %s OR property_address ILIKE %s "
            "ORDER BY id DESC LIMIT 25",
            (like, like),
        ).fetchall()
    return [
        {
            "permit_number": r[0],
            "permit_type_name": r[1],
            "permit_use_name": r[2],
            "property_address": r[3],
            "status": r[4],
            "created_at": r[5].isoformat() if r[5] else None,
            "issued_at": r[6].isoformat() if r[6] else None,
        }
        for r in rows
    ]


# ------------------------------------------------------------------ applicant endpoints
@router.get("/mine")
def list_my_permits(user: dict = Depends(require_permission("permits.submit", "permits.manage"))):
    with pool.connection() as conn:
        rows = conn.execute(
            f"SELECT {_PERMIT_COLS} FROM permits "
            "WHERE applicant_user_id = %s ORDER BY created_at DESC, id DESC",
            (user["id"],),
        ).fetchall()
        return _hydrate_permits(conn, rows, include_internal=has_permission(user, "permits.manage"))


# ------------------------------------------------------------------ parcel lookup
@router.get("/parcels")
def list_parcels(
    q: str = "",
    _: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    like = f"%{q.strip()}%"
    with pool.connection() as conn:
        if q.strip():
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
                "FROM permit_parcels ORDER BY parcel_id ASC LIMIT 100"
            ).fetchall()
    return [
        {
            "id": r[0], "parcel_id": r[1], "address": r[2], "building_name": r[3],
            "suite_name": r[4], "owner_name": r[5], "lot": r[6], "block": r[7],
            "section": r[8], "notes": r[9], "zoning_district": r[10] or "",
            "latitude": r[11], "longitude": r[12],
        }
        for r in rows
    ]


@router.post("/parcels", status_code=201)
def create_or_update_parcel(body: ParcelIn, _: dict = Depends(require_permission("permits.manage"))):
    pid = body.parcel_id.strip()
    if not pid:
        raise HTTPException(status_code=400, detail="Parcel ID is required")
    with pool.connection() as conn:
        row = conn.execute(
            "INSERT INTO permit_parcels (parcel_id, address, building_name, suite_name, owner_name, lot, block, section, notes, zoning_district, latitude, longitude) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
            "ON CONFLICT (parcel_id) DO UPDATE SET "
            "address = EXCLUDED.address, building_name = EXCLUDED.building_name, "
            "suite_name = EXCLUDED.suite_name, owner_name = EXCLUDED.owner_name, "
            "lot = EXCLUDED.lot, block = EXCLUDED.block, section = EXCLUDED.section, notes = EXCLUDED.notes, "
            "zoning_district = EXCLUDED.zoning_district, latitude = COALESCE(EXCLUDED.latitude, permit_parcels.latitude), "
            "longitude = COALESCE(EXCLUDED.longitude, permit_parcels.longitude) "
            "RETURNING id, parcel_id, address, building_name, suite_name, owner_name, lot, block, section, notes, zoning_district, latitude, longitude",
            (pid, body.address.strip(), body.building_name.strip(), body.suite_name.strip(),
             body.owner_name.strip(), body.lot.strip(), body.block.strip(), body.section.strip(), body.notes.strip(),
             body.zoning_district.strip(), body.latitude, body.longitude),
        ).fetchone()
    return {
        "id": row[0], "parcel_id": row[1], "address": row[2], "building_name": row[3],
        "suite_name": row[4], "owner_name": row[5], "lot": row[6], "block": row[7],
        "section": row[8], "notes": row[9], "zoning_district": row[10] or "",
        "latitude": row[11], "longitude": row[12],
    }


@router.delete("/parcels/{parcel_pk}")
def delete_parcel(parcel_pk: int, _: dict = Depends(require_permission("permits.manage"))):
    with pool.connection() as conn:
        row = conn.execute("DELETE FROM permit_parcels WHERE id = %s RETURNING id", (parcel_pk,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Parcel not found")
    return {"deleted": True, "id": parcel_pk}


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
    return [
        {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
        for row in reader
    ]


@router.get("/parcels/import-template.csv")
def download_parcel_import_template(_: dict = Depends(require_permission("permits.manage"))):
    sample = (
        "parcel_id,address,building_name,suite_name,owner_name,lot,block,section,notes\n"
        "12-030-21-01,312 Cedar Lane,,,Jane Doe,4,2,12,Single family residential\n"
    )
    return Response(
        content=sample,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="parcels_import_template.csv"'},
    )


@router.post("/parcels/import-csv")
def import_parcels_csv(
    file: UploadFile = File(...),
    user: dict = Depends(require_permission("permits.manage")),
):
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
    record_audit(user["username"], "permits.parcels_import_csv", f"Imported {imported} parcel(s), skipped {skipped}")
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
        headers={"Content-Disposition": 'attachment; filename="contractors_import_template.csv"'},
    )


@router.post("/contractors/import-csv")
def import_contractors_csv(
    file: UploadFile = File(...),
    user: dict = Depends(require_permission("permits.manage")),
):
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
                        r.get("email", ""),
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
                        r.get("email", ""),
                        r.get("phone", ""),
                        r.get("address", ""),
                        lic_exp,
                        st,
                    ),
                )
            imported += 1
    record_audit(user["username"], "permits.contractors_import_csv", f"Imported {imported} contractor(s), skipped {skipped}")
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
        headers={"Content-Disposition": 'attachment; filename="permits_import_template.csv"'},
    )


@router.post("/import-csv")
def import_historical_permits_csv(
    file: UploadFile = File(...),
    user: dict = Depends(require_permission("permits.manage")),
):
    rows = _read_csv_dict_rows(file)
    imported = 0
    skipped = 0
    errors: list[str] = []
    year = datetime.now(timezone.utc).year
    with pool.connection() as conn:
        for idx, r in enumerate(rows, start=2):
            app_name = (r.get("applicant_name") or "").strip()
            prop_addr = (r.get("property_address") or "").strip()
            if not app_name and not prop_addr:
                skipped += 1
                errors.append(f"Row {idx}: applicant_name or property_address is required")
                continue
            pnum = (r.get("permit_number") or "").strip() or f"PRM-HIST-{year}-{uuid.uuid4().hex[:6].upper()}"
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
            pkind = (r.get("permit_kind") or "construction").strip().lower()
            if pkind not in ("construction", "annual_license"):
                pkind = "construction"
            issued_clause = "now()" if st in ("issued", "closed") else "NULL"
            conn.execute(
                f"INSERT INTO permits "
                f"(permit_number, permit_type_name, permit_use_name, applicant_name, applicant_email, applicant_phone, "
                f" property_address, parcel_id, project_description, fee_amount, payment_status, status, permit_kind, "
                f" accepted_terms, issued_at) "
                f"VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, TRUE, {issued_clause})",
                (
                    pnum,
                    r.get("permit_type_name") or "Imported Permit",
                    r.get("permit_use_name", ""),
                    app_name or "Historical Record",
                    r.get("applicant_email", ""),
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
    record_audit(user["username"], "permits.import_csv", f"Imported {imported} historical permit(s), skipped {skipped}")
    return {"imported": imported, "skipped": skipped, "errors": errors[:25]}


@router.post("", status_code=201)
def create_permit(
    body: PermitCreateIn,
    request: Request,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    if not body.accepted_terms:
        raise HTTPException(status_code=400, detail="You must accept the application terms")
    if not body.applicant_name.strip():
        raise HTTPException(status_code=400, detail="Applicant name is required")

    with pool.connection() as conn, conn.transaction():
        t_row = conn.execute(
            "SELECT id, name, kind, required_fields, custom_fields FROM permit_types WHERE id = %s AND is_active = TRUE",
            (body.permit_type_id,),
        ).fetchone()
        if not t_row:
            raise HTTPException(status_code=400, detail="Selected permit type not found")
        permit_kind = t_row[2] or "construction"
        req_fields = list(t_row[3]) if isinstance(t_row[3], list) else ["property_address"]
        for fld in req_fields:
            val = str(getattr(body, fld, "") or "").strip()
            if not val:
                lbl = _REQUIRED_FIELD_LABELS.get(fld, fld)
                raise HTTPException(status_code=400, detail=f"{lbl} is required for {t_row[1]}")
        custom_fields = list(t_row[4]) if isinstance(t_row[4], list) else []
        custom_data = _clean_custom_data(body.custom_data)
        _validate_custom_data(custom_fields, custom_data, t_row[1])
        u_row = conn.execute(
            "SELECT id, name, fee_amount FROM permit_uses "
            "WHERE id = %s AND permit_type_id = %s AND is_active = TRUE",
            (body.permit_use_id, body.permit_type_id),
        ).fetchone()
        if not u_row:
            raise HTTPException(status_code=400, detail="Selected permit use not found")

        project_name = body.project_name.strip()
        if body.contractor_license.strip():
            comp = _check_contractor_compliance(conn, body.contractor_license.strip())
            if comp["matched"] and not comp["compliant"]:
                raise HTTPException(
                    status_code=400,
                    detail="Contractor Compliance Gate failed: " + "; ".join(comp["issues"]),
                )
        is_mgr = has_permission(user, "permits.manage")
        for ref_id in (body.prerequisite_permit_id, body.related_permit_id):
            if ref_id is not None:
                ref_row = conn.execute(
                    "SELECT id, applicant_user_id, project_name FROM permits WHERE id = %s",
                    (ref_id,),
                ).fetchone()
                if not ref_row:
                    raise HTTPException(status_code=400, detail="Linked permit not found")
                if not is_mgr and ref_row[1] != user["id"]:
                    raise HTTPException(status_code=403, detail="Cannot link to another applicant's permit")
                if not project_name and ref_row[2]:
                    project_name = ref_row[2]

        year = datetime.now(timezone.utc).year
        temp_num = f"PRM-{year}-{uuid.uuid4().hex[:8].upper()}"
        row = conn.execute(
            "INSERT INTO permits "
            "(permit_number, applicant_user_id, applicant_username, "
            " permit_type_id, permit_use_id, permit_type_name, permit_use_name, "
            " applicant_name, applicant_email, applicant_phone, "
            " property_address, building_name, suite_name, parcel_id, owner_name, "
            " contractor_name, contractor_license, project_description, estimated_value, "
            " accepted_terms, status, fee_amount, permit_kind, project_name, custom_data) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, TRUE, 'submitted', %s, %s, %s, %s::jsonb) "
            "RETURNING id",
            (
                temp_num,
                user["id"],
                user["username"],
                t_row[0],
                u_row[0],
                t_row[1],
                u_row[1],
                body.applicant_name.strip(),
                body.applicant_email.strip(),
                body.applicant_phone.strip(),
                body.property_address.strip(),
                body.building_name.strip(),
                body.suite_name.strip(),
                body.parcel_id.strip(),
                body.owner_name.strip(),
                body.contractor_name.strip(),
                body.contractor_license.strip(),
                body.project_description.strip(),
                body.estimated_value.strip(),
                u_row[2] or "",
                permit_kind,
                project_name,
                json.dumps(custom_data),
            ),
        ).fetchone()
        permit_id = row[0]
        final_num = f"PRM-{year}-{permit_id:04d}"
        conn.execute(
            "UPDATE permits SET permit_number = %s WHERE id = %s",
            (final_num, permit_id),
        )
        if body.prerequisite_permit_id is not None and body.prerequisite_permit_id != permit_id:
            conn.execute(
                "INSERT INTO permit_links (source_permit_id, target_permit_id, link_type) "
                "VALUES (%s, %s, 'enables') ON CONFLICT DO NOTHING",
                (body.prerequisite_permit_id, permit_id),
            )
        if body.related_permit_id is not None and body.related_permit_id != permit_id and body.related_permit_id != body.prerequisite_permit_id:
            conn.execute(
                "INSERT INTO permit_links (source_permit_id, target_permit_id, link_type) "
                "VALUES (%s, %s, 'related') ON CONFLICT DO NOTHING",
                (body.related_permit_id, permit_id),
            )
        conn.execute(
            "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
            "VALUES (%s, 'Submitted', %s, %s)",
            (permit_id, user["username"], f"{t_row[1]} — {u_row[1]}"),
        )
        result = _get_permit_or_404(conn, permit_id, include_internal=has_permission(user, "permits.manage"))
        applicant_email = _resolve_applicant_email(conn, result)
        pay_url = build_external_payment_url(_load_settings(conn).get("payment_url", ""), result)
    send_notification_email(
        "permits_submitted",
        f"[DocketHall] New Permit Application {final_num}",
        f"Permit {final_num} ({t_row[1]} — {u_row[1]}) was submitted by {user['username']} for {body.property_address.strip()}.",
        link_path=f"/app#permits-review/{permit_id}",
        request=request,
    )
    if applicant_email:
        email_body = (
            f"Your permit application {final_num} ({t_row[1]} — {u_row[1]}) for {body.property_address.strip()} "
            f"has been received and is now in 'submitted' status."
        )
        if pay_url:
            email_body += f"\n\nPay online: {pay_url}"
        send_direct_email(
            [applicant_email],
            f"[DocketHall] Permit Application Received: {final_num}",
            email_body,
            link_path="/app#my-permits",
            request=request,
        )
    return result


def build_external_payment_url(base_url: str, permit: dict) -> str:
    """Build an external payment portal URL (with CP Teller query-string pre-fill when applicable)."""
    raw = (base_url or "").strip()
    if not raw:
        return ""
    import urllib.parse
    parsed = urllib.parse.urlsplit(raw)
    host = (parsed.hostname or "").lower()
    if not (host == "cpteller.com" or host.endswith(".cpteller.com")):
        return raw

    params = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
    pnum = (permit.get("permit_number") or "").strip()
    if pnum:
        params["Account"] = [f"~{pnum}"]
    fee_raw = (permit.get("fee_amount") or "").strip()
    m_amt = re.match(r"^\$?\s*([0-9]+(?:,[0-9]{3})*(?:\.[0-9]{1,2})?)\s*$", fee_raw)
    if m_amt:
        params["Amount"] = [m_amt.group(1).replace(",", "")]
    full_name = (permit.get("applicant_name") or "").strip()
    if full_name:
        parts = full_name.split(None, 1)
        params["FirstName"] = [parts[0]]
        if len(parts) > 1:
            params["LastName"] = [parts[1]]
    addr = (permit.get("property_address") or "").strip()
    if addr:
        params["Address1"] = [addr]
    email = (permit.get("applicant_email") or "").strip()
    if email:
        params["Email"] = [email]
    phone = (permit.get("applicant_phone") or "").strip()
    if phone:
        params["Phone"] = [phone]
    new_query = urllib.parse.urlencode(params, doseq=True)
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, parsed.path, new_query, parsed.fragment))


@router.get("/export.csv")
def export_permits_csv(
    status: str | None = None,
    q: str = "",
    _: dict = Depends(require_permission("permits.manage")),
):
    with pool.connection() as conn:
        rows = conn.execute(
            f"SELECT {_PERMIT_COLS} FROM permits ORDER BY created_at DESC, id DESC"
        ).fetchall()
        permits = _hydrate_permits(conn, rows, include_internal=False)

    ql = q.strip().lower()
    buf = io.StringIO()
    w = safe_csv_writer(buf)
    w.writerow([
        "Permit Number", "Status", "Permit Type", "Permit Use",
        "Applicant Name", "Applicant Email", "Property Address", "Parcel ID",
        "Fee Amount", "Payment Status", "Assigned To", "Issued At", "Expires At", "Created At",
    ])
    for p in permits:
        if status and status != "all" and p["status"] != status:
            continue
        if ql:
            hay = f"{p['permit_number']} {p['permit_type_name']} {p['permit_use_name']} {p['applicant_name']} {p['property_address']} {p['parcel_id']}".lower()
            if ql not in hay:
                continue
        w.writerow([
            p["permit_number"], p["status"], p["permit_type_name"], p["permit_use_name"],
            p["applicant_name"], p["applicant_email"], p["property_address"], p["parcel_id"],
            p["fee_amount"], p["payment_status"], p["assigned_to"],
            p["issued_at"] or "", p["expires_at"] or "", p["created_at"] or "",
        ])
    return Response(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="permits_export.csv"'},
    )


@router.get("/contractors/check")
def check_contractor_license(
    license: str = "",
    _: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    with pool.connection() as conn:
        return _check_contractor_compliance(conn, license)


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
            f"SELECT {_CONTRACTOR_COLS} FROM contractor_licenses "
            "WHERE (%s = '' OR status = %s) "
            "AND (%s = '%%' OR license_number ILIKE %s OR business_name ILIKE %s OR contact_name ILIKE %s OR license_type ILIKE %s) "
            "ORDER BY business_name ASC, id ASC",
            (st, st, ql, ql, ql, ql, ql),
        ).fetchall()
    return [_row_to_contractor(r) for r in rows]


@router.post("/contractors", status_code=201)
def create_contractor(body: ContractorIn, user: dict = Depends(require_permission("permits.manage"))):
    lic = body.license_number.strip()
    biz = body.business_name.strip()
    if not lic or not biz:
        raise HTTPException(status_code=400, detail="License number and business name are required")
    status = body.status.strip().lower()
    if status not in CONTRACTOR_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid contractor status")
    lic_exp = _parse_optional_date(body.license_expires_at, "License expiration date")
    ins_exp = _parse_optional_date(body.insurance_expires_at, "Insurance expiration date")
    bond_exp = _parse_optional_date(body.bond_expires_at, "Bond expiration date")
    with pool.connection() as conn:
        exists = conn.execute(
            "SELECT id FROM contractor_licenses WHERE LOWER(license_number) = LOWER(%s)",
            (lic,),
        ).fetchone()
        if exists:
            raise HTTPException(status_code=409, detail=f"License number {lic} already exists")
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
    record_audit(user["username"], "permits.contractor_create", f"{lic} ({biz})")
    return _row_to_contractor(row)


@router.patch("/contractors/{contractor_id}")
def update_contractor(
    contractor_id: int,
    body: ContractorPatch,
    user: dict = Depends(require_permission("permits.manage")),
):
    if body.status is not None and body.status.strip().lower() not in CONTRACTOR_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid contractor status")
    with pool.connection() as conn:
        cur = conn.execute(
            f"SELECT {_CONTRACTOR_COLS} FROM contractor_licenses WHERE id = %s",
            (contractor_id,),
        ).fetchone()
        if not cur:
            raise HTTPException(status_code=404, detail="Contractor license not found")
        lic_exp = _parse_optional_date(body.license_expires_at, "License expiration date") if body.license_expires_at is not None else cur[8]
        ins_exp = _parse_optional_date(body.insurance_expires_at, "Insurance expiration date") if body.insurance_expires_at is not None else cur[11]
        bond_exp = _parse_optional_date(body.bond_expires_at, "Bond expiration date") if body.bond_expires_at is not None else cur[13]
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
    record_audit(user["username"], "permits.contractor_update", f"Updated contractor #{contractor_id}")
    return _row_to_contractor(row)


@router.delete("/contractors/{contractor_id}")
def delete_contractor(contractor_id: int, user: dict = Depends(require_permission("permits.manage"))):
    with pool.connection() as conn:
        row = conn.execute(
            "DELETE FROM contractor_licenses WHERE id = %s RETURNING id, license_number, business_name",
            (contractor_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Contractor license not found")
    record_audit(user["username"], "permits.contractor_delete", f"Deleted {row[1]} ({row[2]})")
    return {"deleted": True, "id": contractor_id}




# ------------------------------------------------------------------ staff endpoints
@router.get("")
def list_all_permits(_: dict = Depends(require_permission("permits.manage"))):
    with pool.connection() as conn:
        rows = conn.execute(
            f"SELECT {_PERMIT_COLS} FROM permits ORDER BY created_at DESC, id DESC"
        ).fetchall()
        return _hydrate_permits(conn, rows)


@router.patch("/{permit_id}")
def update_permit(
    permit_id: int,
    body: PermitPatchIn,
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    if body.status is not None and body.status not in PERMIT_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid permit status")
    if body.payment_status is not None and body.payment_status not in PAYMENT_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid payment status")

    with pool.connection() as conn, conn.transaction():
        cur = _get_permit_or_404(conn, permit_id)
        applicant_email = _resolve_applicant_email(conn, cur)
        next_status = body.status if body.status is not None else cur["status"]
        eff_license = (
            body.contractor_license.strip()
            if body.contractor_license is not None
            else (cur.get("contractor_license") or "").strip()
        )
        if next_status == "issued" and eff_license and not body.override_compliance:
            comp = _check_contractor_compliance(conn, eff_license)
            if comp["matched"] and not comp["compliant"]:
                raise HTTPException(
                    status_code=400,
                    detail="Contractor Compliance Gate failed before issuance: " + "; ".join(comp["issues"]),
                )
        issued_clause = ", issued_at = COALESCE(issued_at, now())" if next_status == "issued" else ""
        closed_clause = ", closed_at = COALESCE(closed_at, now())" if next_status == "closed" else ""
        exp_clause = ""
        exp_params: tuple = ()
        if body.expires_at is not None:
            exp_val = body.expires_at.strip()
            if exp_val == "":
                exp_clause = ", expires_at = NULL"
            else:
                try:
                    date.fromisoformat(exp_val)
                except ValueError:
                    raise HTTPException(status_code=400, detail="Expiration date must be YYYY-MM-DD")
                exp_clause = ", expires_at = %s"
                exp_params = (exp_val,)
        elif next_status == "issued" and not cur.get("expires_at") and cur.get("permit_type_id"):
            rule_row = conn.execute(
                "SELECT expiration_rule FROM permit_types WHERE id = %s",
                (cur["permit_type_id"],),
            ).fetchone()
            rule = rule_row[0] if rule_row else "none"
            if rule == "calendar_year":
                exp_clause = ", expires_at = %s"
                exp_params = (f"{date.today().year}-12-31",)
            elif rule == "one_year":
                exp_clause = ", expires_at = %s"
                exp_params = ((date.today() + timedelta(days=365)).isoformat(),)
        conn.execute(
            f"UPDATE permits SET "
            f"status = COALESCE(%s, status), "
            f"fee_amount = COALESCE(%s, fee_amount), "
            f"payment_status = COALESCE(%s, payment_status), "
            f"review_notes = COALESCE(%s, review_notes), "
            f"assigned_to = COALESCE(%s, assigned_to), "
            f"applicant_name = COALESCE(%s, applicant_name), "
            f"applicant_email = COALESCE(%s, applicant_email), "
            f"applicant_phone = COALESCE(%s, applicant_phone), "
            f"property_address = COALESCE(%s, property_address), "
            f"building_name = COALESCE(%s, building_name), "
            f"suite_name = COALESCE(%s, suite_name), "
            f"parcel_id = COALESCE(%s, parcel_id), "
            f"owner_name = COALESCE(%s, owner_name), "
            f"contractor_name = COALESCE(%s, contractor_name), "
            f"contractor_license = COALESCE(%s, contractor_license), "
            f"project_description = COALESCE(%s, project_description), "
            f"estimated_value = COALESCE(%s, estimated_value), "
            f"project_name = COALESCE(%s, project_name), "
            f"custom_data = COALESCE(%s::jsonb, custom_data), "
            f"planning_data = COALESCE(%s::jsonb, planning_data), "
            f"reviewed_by = %s, "
            f"updated_at = now(){issued_clause}{closed_clause}{exp_clause} "
            f"WHERE id = %s",
            (
                body.status,
                body.fee_amount.strip() if body.fee_amount is not None else None,
                body.payment_status,
                body.review_notes.strip() if body.review_notes is not None else None,
                body.assigned_to.strip() if body.assigned_to is not None else None,
                body.applicant_name.strip() if body.applicant_name is not None else None,
                body.applicant_email.strip() if body.applicant_email is not None else None,
                body.applicant_phone.strip() if body.applicant_phone is not None else None,
                body.property_address.strip() if body.property_address is not None else None,
                body.building_name.strip() if body.building_name is not None else None,
                body.suite_name.strip() if body.suite_name is not None else None,
                body.parcel_id.strip() if body.parcel_id is not None else None,
                body.owner_name.strip() if body.owner_name is not None else None,
                body.contractor_name.strip() if body.contractor_name is not None else None,
                body.contractor_license.strip() if body.contractor_license is not None else None,
                body.project_description.strip() if body.project_description is not None else None,
                body.estimated_value.strip() if body.estimated_value is not None else None,
                body.project_name.strip() if body.project_name is not None else None,
                json.dumps(_clean_custom_data(body.custom_data)) if body.custom_data is not None else None,
                json.dumps(_clean_planning_data(body.planning_data)) if body.planning_data is not None else None,
                user["username"],
                *exp_params,
                permit_id,
            ),
        )
        changes = []
        email_changes = []
        if body.status is not None and body.status != cur["status"]:
            changes.append(f"Status -> {body.status}")
            email_changes.append(f"Status: {cur['status']} -> {body.status}")
        if body.payment_status is not None and body.payment_status != cur["payment_status"]:
            changes.append(f"Payment -> {body.payment_status}")
            email_changes.append(f"Payment Status: {cur['payment_status']} -> {body.payment_status}")
        if body.fee_amount is not None and body.fee_amount.strip() != cur["fee_amount"]:
            changes.append(f"Fee -> {body.fee_amount.strip()}")
            email_changes.append(f"Fee Amount: {body.fee_amount.strip()}")
        if body.assigned_to is not None and body.assigned_to.strip() != cur["assigned_to"]:
            changes.append(f"Assigned -> {body.assigned_to.strip()}")
            email_changes.append(f"Assigned To: {body.assigned_to.strip() or '(unassigned)'}")
        changed_detail_fields = [
            fld for fld in (
                "applicant_name", "applicant_email", "applicant_phone", "property_address",
                "building_name", "suite_name", "parcel_id", "owner_name",
                "contractor_name", "contractor_license", "project_description", "estimated_value",
                "project_name",
            )
            if getattr(body, fld) is not None and getattr(body, fld).strip() != (cur.get(fld) or "")
        ]
        if changed_detail_fields:
            changes.append("Application Details Updated")
            email_changes.append("Updated Fields: " + ", ".join(f.replace("_", " ") for f in changed_detail_fields))
        if body.custom_data is not None:
            email_changes.append("Custom Application Fields updated")
        if body.planning_data is not None:
            email_changes.append("Planning & Zoning Data updated")
        if body.expires_at is not None:
            email_changes.append(f"Expiration Date: {body.expires_at.strip() or '(cleared)'}")
        notes_changed = body.review_notes is not None and body.review_notes.strip() != cur["review_notes"]
        if notes_changed:
            email_changes.append("Review Notes updated")
        if changes or notes_changed:
            conn.execute(
                "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
                "VALUES (%s, %s, %s, %s)",
                (
                    permit_id,
                    ", ".join(changes) if changes else "Review Updated",
                    user["username"],
                    (body.review_notes or "").strip(),
                ),
            )
        status_changed = body.status is not None and body.status != cur["status"]
        result = _get_permit_or_404(conn, permit_id, include_internal=has_permission(user, "permits.manage"))
    if status_changed:
        record_audit(user["username"], "permit.status_changed", "permits", cur["permit_number"], f"{cur['permit_number']}: {cur['status']} -> {body.status}")
        if applicant_email:
            send_direct_email(
                [applicant_email],
                f"[DocketHall] Permit {cur['permit_number']} Status Updated: {body.status.replace('_', ' ').title()}",
                f"Your permit application {cur['permit_number']} ({cur['property_address']}) status was updated to '{body.status.replace('_', ' ')}'.",
                link_path="/app#my-permits",
                request=request,
            )
    if email_changes:
        action_summary = f"Status: {body.status}" if status_changed else "Details Updated"
        _notify_permit_staff(
            "permits_updated",
            result,
            action_summary,
            "\n".join(email_changes),
            user["username"],
            request=request,
        )
    return result


class PermitWatchersIn(BaseModel):
    user_ids: list[int] = []


@router.put("/{permit_id}/watchers")
def update_permit_watchers(
    permit_id: int,
    body: PermitWatchersIn,
    user: dict = Depends(require_permission("permits.manage")),
):
    clean_ids = sorted({int(uid) for uid in body.user_ids})
    with pool.connection() as conn:
        _get_permit_or_404(conn, permit_id)
        with conn.transaction():
            conn.execute("DELETE FROM permit_watchers WHERE permit_id = %s", (permit_id,))
            if clean_ids:
                valid_rows = conn.execute(
                    "SELECT id FROM users WHERE id = ANY(%s) AND is_active = TRUE",
                    (clean_ids,),
                ).fetchall()
                for (uid,) in valid_rows:
                    conn.execute(
                        "INSERT INTO permit_watchers (permit_id, user_id, added_by) "
                        "VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
                        (permit_id, uid, user["username"]),
                    )
        return _get_permit_or_404(conn, permit_id, include_internal=True)


# ------------------------------------------------------------------ workflow steps
@router.post("/{permit_id}/workflow", status_code=201)
def add_workflow_step(
    permit_id: int,
    body: WorkflowStepIn,
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    if body.status not in WORKFLOW_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid workflow status")
    if not body.step_name.strip():
        raise HTTPException(status_code=400, detail="Step name is required")
    with pool.connection() as conn, conn.transaction():
        _get_permit_or_404(conn, permit_id)
        done_at = "now()" if body.status in ("approved", "na") else "NULL"
        conn.execute(
            f"INSERT INTO permit_workflow_steps (permit_id, step_name, department, assigned_to, status, notes, completed_at) "
            f"VALUES (%s, %s, %s, %s, %s, %s, {done_at})",
            (permit_id, body.step_name.strip(), body.department.strip(), body.assigned_to.strip(), body.status, body.notes.strip()),
        )
        conn.execute(
            "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
            "VALUES (%s, 'Workflow Step Added', %s, %s)",
            (permit_id, user["username"], body.step_name.strip()),
        )
        updated = _get_permit_or_404(conn, permit_id, include_internal=has_permission(user, "permits.manage"))
    _notify_permit_staff(
        "permits_activity",
        updated,
        "Workflow Step Added",
        f"Step: {body.step_name.strip()} ({body.status})",
        user["username"],
        request=request,
    )
    return updated


@router.patch("/{permit_id}/workflow/{step_id}")
def update_workflow_step(
    permit_id: int,
    step_id: int,
    body: WorkflowStepPatch,
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    if body.status is not None and body.status not in WORKFLOW_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid workflow status")
    with pool.connection() as conn:
        comp_clause = ""
        if body.status in ("approved", "na"):
            comp_clause = ", completed_at = COALESCE(completed_at, now())"
        elif body.status in ("pending", "in_progress", "revisions_required"):
            comp_clause = ", completed_at = NULL"
        row = conn.execute(
            f"UPDATE permit_workflow_steps SET "
            f"status = COALESCE(%s, status), "
            f"assigned_to = COALESCE(%s, assigned_to), "
            f"notes = COALESCE(%s, notes){comp_clause} "
            f"WHERE id = %s AND permit_id = %s RETURNING step_name, status",
            (
                body.status,
                body.assigned_to.strip() if body.assigned_to is not None else None,
                body.notes.strip() if body.notes is not None else None,
                step_id,
                permit_id,
            ),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Workflow step not found")
        conn.execute(
            "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
            "VALUES (%s, 'Workflow Updated', %s, %s)",
            (permit_id, user["username"], f"{row[0]} -> {row[1]}"),
        )
        updated = _get_permit_or_404(conn, permit_id, include_internal=has_permission(user, "permits.manage"))
    _notify_permit_staff(
        "permits_activity",
        updated,
        "Workflow Step Updated",
        f"Step: {row[0]} -> {row[1]}",
        user["username"],
        request=request,
    )
    return updated


@router.delete("/{permit_id}/workflow/{step_id}")
def delete_workflow_step(
    permit_id: int,
    step_id: int,
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    with pool.connection() as conn:
        row = conn.execute(
            "DELETE FROM permit_workflow_steps WHERE id = %s AND permit_id = %s RETURNING step_name",
            (step_id, permit_id),
        ).fetchone()
        updated = _get_permit_or_404(conn, permit_id, include_internal=has_permission(user, "permits.manage"))
    if row:
        _notify_permit_staff(
            "permits_activity",
            updated,
            "Workflow Step Removed",
            f"Step: {row[0]}",
            user["username"],
            request=request,
        )
    return updated


# ------------------------------------------------------------------ inspections
@router.get("/inspections/queue")
def list_inspection_queue(
    result: str = "scheduled",
    inspector: str = "",
    _: dict = Depends(require_permission("permits.manage")),
):
    res_filter = result.strip().lower()
    insp_filter = f"%{inspector.strip()}%"
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT i.id, i.permit_id, p.permit_number, p.property_address, p.permit_type_name, "
            "       i.inspection_type, i.scheduled_date, i.requested_window, i.inspector, "
            "       i.result, i.notes, i.checklist, i.signature_data, i.signed_by, i.completed_at, i.created_at "
            "FROM permit_inspections i "
            "JOIN permits p ON p.id = i.permit_id "
            "WHERE (%s = '' OR i.result = %s) "
            "AND (%s = '%%' OR i.inspector ILIKE %s) "
            "ORDER BY CASE WHEN i.scheduled_date = '' THEN 1 ELSE 0 END, i.scheduled_date ASC, i.id ASC",
            (res_filter, res_filter, insp_filter, insp_filter),
        ).fetchall()
    return [
        {
            "id": r[0],
            "permit_id": r[1],
            "permit_number": r[2],
            "property_address": r[3],
            "permit_type_name": r[4],
            "inspection_type": r[5],
            "scheduled_date": r[6],
            "requested_window": r[7] or "",
            "inspector": r[8],
            "result": r[9],
            "notes": r[10],
            "checklist": r[11] if isinstance(r[11], list) else [],
            "signature_data": r[12] or "",
            "signed_by": r[13] or "",
            "completed_at": r[14].isoformat() if r[14] else None,
            "created_at": r[15].isoformat() if r[15] else None,
        }
        for r in rows
    ]


@router.post("/{permit_id}/inspections", status_code=201)
def add_inspection(
    permit_id: int,
    body: InspectionIn,
    request: Request,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    if not body.inspection_type.strip():
        raise HTTPException(status_code=400, detail="Inspection type is required")
    is_mgr = has_permission(user, "permits.manage")
    result = body.result if (is_mgr and body.result in INSPECTION_RESULTS) else "scheduled"
    checklist = _clean_checklist(body.checklist)
    if not checklist:
        checklist = _default_checklist_for(body.inspection_type)
    with pool.connection() as conn, conn.transaction():
        permit = _get_permit_or_404(conn, permit_id)
        _check_permit_access(permit, user)
        if not is_mgr and permit["status"] not in ("approved", "issued"):
            raise HTTPException(
                status_code=400,
                detail="Self-service inspection scheduling is available once a permit is Approved or Issued.",
            )
        applicant_email = _resolve_applicant_email(conn, permit)
        comp_val = "now()" if result in ("passed", "failed", "partial") else "NULL"
        conn.execute(
            f"INSERT INTO permit_inspections (permit_id, inspection_type, scheduled_date, requested_window, inspector, result, notes, checklist, completed_at) "
            f"VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, {comp_val})",
            (
                permit_id,
                body.inspection_type.strip(),
                body.scheduled_date.strip(),
                body.requested_window.strip(),
                body.inspector.strip() if is_mgr else "",
                result,
                body.notes.strip(),
                json.dumps(checklist),
            ),
        )
        conn.execute(
            "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
            "VALUES (%s, %s, %s, %s)",
            (permit_id, "Inspection Scheduled" if result == "scheduled" else f"Inspection {result}", user["username"], body.inspection_type.strip()),
        )
        updated = _get_permit_or_404(conn, permit_id, include_internal=is_mgr)
    _notify_permit_staff(
        "permits_activity",
        updated,
        "Inspection Scheduled" if result == "scheduled" else f"Inspection {result.title()}",
        f"Type: {body.inspection_type.strip()}" + (f" ({body.scheduled_date.strip()})" if body.scheduled_date.strip() else ""),
        user["username"],
        request=request,
    )
    if is_mgr and applicant_email:
        send_direct_email(
            [applicant_email],
            f"[DocketHall] Inspection {result.title()} — Permit {permit['permit_number']}",
            f"An inspection ({body.inspection_type.strip()}) for permit {permit['permit_number']} ({permit['property_address']}) is {result}"
            + (f" for {body.scheduled_date.strip()}" if body.scheduled_date.strip() else "")
            + ".",
            link_path="/app#my-permits",
            request=request,
        )
    return updated


@router.patch("/{permit_id}/inspections/{insp_id}")
def update_inspection(
    permit_id: int,
    insp_id: int,
    body: InspectionPatch,
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    if body.result is not None and body.result not in INSPECTION_RESULTS:
        raise HTTPException(status_code=400, detail="Invalid inspection result")
    checklist_json = json.dumps(_clean_checklist(body.checklist)) if body.checklist is not None else None
    with pool.connection() as conn:
        permit = _get_permit_or_404(conn, permit_id)
        applicant_email = _resolve_applicant_email(conn, permit)
        comp_clause = ""
        if body.result in ("passed", "failed", "partial"):
            comp_clause = ", completed_at = COALESCE(completed_at, now())"
        elif body.result in ("scheduled", "cancelled"):
            comp_clause = ", completed_at = NULL"
        row = conn.execute(
            f"UPDATE permit_inspections SET "
            f"scheduled_date = COALESCE(%s, scheduled_date), "
            f"requested_window = COALESCE(%s, requested_window), "
            f"inspector = COALESCE(%s, inspector), "
            f"result = COALESCE(%s, result), "
            f"notes = COALESCE(%s, notes), "
            f"checklist = COALESCE(%s::jsonb, checklist), "
            f"signature_data = COALESCE(%s, signature_data), "
            f"signed_by = COALESCE(%s, signed_by){comp_clause} "
            f"WHERE id = %s AND permit_id = %s RETURNING inspection_type, result",
            (
                body.scheduled_date.strip() if body.scheduled_date is not None else None,
                body.requested_window.strip() if body.requested_window is not None else None,
                body.inspector.strip() if body.inspector is not None else None,
                body.result,
                body.notes.strip() if body.notes is not None else None,
                checklist_json,
                body.signature_data if body.signature_data is not None else None,
                body.signed_by.strip() if body.signed_by is not None else None,
                insp_id,
                permit_id,
            ),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Inspection not found")
        conn.execute(
            "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
            "VALUES (%s, 'Inspection Updated', %s, %s)",
            (permit_id, user["username"], f"{row[0]} -> {row[1]}"),
        )
        updated = _get_permit_or_404(conn, permit_id, include_internal=has_permission(user, "permits.manage"))
    _notify_permit_staff(
        "permits_activity",
        updated,
        f"Inspection Updated ({row[1].title()})",
        f"Type: {row[0]} -> {row[1]}",
        user["username"],
        request=request,
    )
    if applicant_email:
        send_direct_email(
            [applicant_email],
            f"[DocketHall] Inspection Updated ({row[1].title()}) — Permit {permit['permit_number']}",
            f"Inspection '{row[0]}' for permit {permit['permit_number']} ({permit['property_address']}) is now marked '{row[1]}'.",
            link_path="/app#my-permits",
            request=request,
        )
    return updated


@router.delete("/{permit_id}/inspections/{insp_id}")
def delete_inspection(
    permit_id: int,
    insp_id: int,
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    with pool.connection() as conn:
        row = conn.execute(
            "DELETE FROM permit_inspections WHERE id = %s AND permit_id = %s RETURNING inspection_type",
            (insp_id, permit_id),
        ).fetchone()
        updated = _get_permit_or_404(conn, permit_id, include_internal=has_permission(user, "permits.manage"))
    if row:
        _notify_permit_staff(
            "permits_activity",
            updated,
            "Inspection Removed",
            f"Type: {row[0]}",
            user["username"],
            request=request,
        )
    return updated


# ------------------------------------------------------------------ messages
@router.post("/{permit_id}/messages", status_code=201)
def post_permit_message(
    permit_id: int,
    body: PermitMessageIn,
    request: Request,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    text = body.body.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Message text is required")
    is_mgr = has_permission(user, "permits.manage")
    internal = bool(body.is_internal and is_mgr)
    with pool.connection() as conn, conn.transaction():
        permit = _get_permit_or_404(conn, permit_id)
        _check_permit_access(permit, user)
        applicant_email = _resolve_applicant_email(conn, permit)
        conn.execute(
            "INSERT INTO permit_messages (permit_id, sender_username, sender_role, is_internal, body) "
            "VALUES (%s, %s, %s, %s, %s)",
            (permit_id, user["username"], user["role"], internal, text),
        )
        conn.execute(
            "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
            "VALUES (%s, %s, %s, %s)",
            (permit_id, "Internal Note Added" if internal else "Message Sent", user["username"], text[:120]),
        )
        updated = _get_permit_or_404(conn, permit_id, include_internal=is_mgr)
    _notify_permit_staff(
        "permits_activity",
        updated,
        "Internal Note Added" if internal else "New Permit Message",
        text[:300],
        user["username"],
        request=request,
    )
    if is_mgr and not internal and applicant_email and user["id"] != permit.get("applicant_user_id"):
        send_direct_email(
            [applicant_email],
            f"[DocketHall] New Message on Permit {permit['permit_number']}",
            f"{user['username']} sent a message regarding permit {permit['permit_number']} ({permit['property_address']}):\n\n{text}",
            link_path="/app#my-permits",
            request=request,
        )
    return updated


@router.post("/{permit_id}/renew", status_code=201)
def renew_permit(
    permit_id: int,
    request: Request,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    """Clone an existing permit or annual license into a fresh renewal application."""
    with pool.connection() as conn:
        src = _get_permit_or_404(conn, permit_id)
        _check_permit_access(src, user)
        fee_val = src["fee_amount"]
        if src.get("permit_use_id"):
            u_row = conn.execute(
                "SELECT fee_amount FROM permit_uses WHERE id = %s",
                (src["permit_use_id"],),
            ).fetchone()
            if u_row and u_row[0]:
                fee_val = u_row[0]

        year = datetime.now(timezone.utc).year
        temp_num = f"PRM-{year}-{uuid.uuid4().hex[:8].upper()}"
        row = conn.execute(
            "INSERT INTO permits "
            "(permit_number, applicant_user_id, applicant_username, "
            " permit_type_id, permit_use_id, permit_type_name, permit_use_name, "
            " applicant_name, applicant_email, applicant_phone, "
            " property_address, building_name, suite_name, parcel_id, owner_name, "
            " contractor_name, contractor_license, project_description, estimated_value, "
            " accepted_terms, status, fee_amount, permit_kind, renewed_from_id) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, TRUE, 'submitted', %s, %s, %s) "
            "RETURNING id",
            (
                temp_num,
                src["applicant_user_id"] or user["id"],
                src["applicant_username"] or user["username"],
                src["permit_type_id"],
                src["permit_use_id"],
                src["permit_type_name"],
                src["permit_use_name"],
                src["applicant_name"],
                src["applicant_email"],
                src["applicant_phone"],
                src["property_address"],
                src["building_name"],
                src["suite_name"],
                src["parcel_id"],
                src["owner_name"],
                src["contractor_name"],
                src["contractor_license"],
                src["project_description"],
                src["estimated_value"],
                fee_val or "",
                src.get("permit_kind") or "construction",
                permit_id,
            ),
        ).fetchone()
        new_id = row[0]
        final_num = f"PRM-{year}-{new_id:04d}"
        conn.execute("UPDATE permits SET permit_number = %s WHERE id = %s", (final_num, new_id))
        conn.execute(
            "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
            "VALUES (%s, 'Renewal Submitted', %s, %s)",
            (new_id, user["username"], f"Renewed from {src['permit_number']}"),
        )
        result = _get_permit_or_404(conn, new_id, include_internal=has_permission(user, "permits.manage"))
        applicant_email = _resolve_applicant_email(conn, result)
        pay_url = build_external_payment_url(_load_settings(conn).get("payment_url", ""), result)
    send_notification_email(
        "permits_submitted",
        f"[DocketHall] Renewal Application {final_num} (from {src['permit_number']})",
        f"Renewal {final_num} ({src['permit_type_name']} — {src['permit_use_name']}) was submitted by {user['username']}.",
        link_path=f"/app#permits-review/{new_id}",
        request=request,
    )
    if applicant_email:
        email_body = (
            f"Your renewal application {final_num} ({src['permit_type_name']} — {src['permit_use_name']}) "
            f"from {src['permit_number']} has been received and is now in 'submitted' status."
        )
        if pay_url:
            email_body += f"\n\nPay online: {pay_url}"
        send_direct_email(
            [applicant_email],
            f"[DocketHall] Renewal Application Received: {final_num}",
            email_body,
            link_path="/app#my-permits",
            request=request,
        )
    return result


@router.delete("/{permit_id}")
def delete_permit(permit_id: int, admin: dict = Depends(require_permission("permits.manage"))):
    with pool.connection() as conn:
        keys = [
            r[0]
            for r in conn.execute(
                "SELECT object_key FROM permit_documents WHERE permit_id = %s", (permit_id,)
            ).fetchall()
        ]
        row = conn.execute("DELETE FROM permits WHERE id = %s RETURNING id, permit_number", (permit_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Permit not found")
    _remove_storage_objects(keys)
    record_audit(admin["username"], "permit.deleted", "permits", row[1], f"Deleted permit {row[1]}")
    return {"deleted": True, "id": permit_id}


# ------------------------------------------------------------------ catalog & portal settings admin
@router.get("/admin/catalog")
def get_admin_catalog(_: dict = Depends(require_permission("permits.manage"))):
    with pool.connection() as conn:
        return _load_catalog(conn, active_only=False)


@router.put("/admin/settings")
def update_portal_settings(
    body: PortalSettingsIn,
    _: dict = Depends(require_permission("permits.manage")),
):
    with pool.connection() as conn:
        conn.execute(
            "INSERT INTO permit_portal_settings "
            "(id, general_instructions, required_documents_note, fee_schedule_url, "
            " fee_schedule_label, payment_instructions, payment_url, updated_at) "
            "VALUES (1, %s, %s, %s, %s, %s, %s, now()) "
            "ON CONFLICT (id) DO UPDATE SET "
            "general_instructions = EXCLUDED.general_instructions, "
            "required_documents_note = EXCLUDED.required_documents_note, "
            "fee_schedule_url = EXCLUDED.fee_schedule_url, "
            "fee_schedule_label = EXCLUDED.fee_schedule_label, "
            "payment_instructions = EXCLUDED.payment_instructions, "
            "payment_url = EXCLUDED.payment_url, "
            "updated_at = now()",
            (
                body.general_instructions.strip(),
                body.required_documents_note.strip(),
                body.fee_schedule_url.strip(),
                body.fee_schedule_label.strip(),
                body.payment_instructions.strip(),
                body.payment_url.strip(),
            ),
        )
        return _load_settings(conn)


@router.post("/{permit_id}/links")
def add_permit_link(
    permit_id: int,
    body: PermitLinkIn,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    if body.related_permit_id == permit_id:
        raise HTTPException(status_code=400, detail="Cannot link a permit to itself")
    is_mgr = has_permission(user, "permits.manage")
    with pool.connection() as conn:
        cur = _get_permit_or_404(conn, permit_id, include_internal=is_mgr)
        _check_permit_access(cur, user)
        other = conn.execute(
            "SELECT id, applicant_user_id, permit_number FROM permits WHERE id = %s",
            (body.related_permit_id,),
        ).fetchone()
        if not other:
            raise HTTPException(status_code=404, detail="Related permit not found")
        if not is_mgr and other[1] != user["id"]:
            raise HTTPException(status_code=403, detail="Cannot link to another applicant's permit")
        if body.relationship == "enabled_by":
            src_id, tgt_id, ltype = body.related_permit_id, permit_id, "enables"
        elif body.relationship == "enables":
            src_id, tgt_id, ltype = permit_id, body.related_permit_id, "enables"
        else:
            src_id, tgt_id, ltype = permit_id, body.related_permit_id, "related"
        conn.execute(
            "INSERT INTO permit_links (source_permit_id, target_permit_id, link_type, notes) "
            "VALUES (%s, %s, %s, %s) ON CONFLICT (source_permit_id, target_permit_id, link_type) DO NOTHING",
            (src_id, tgt_id, ltype, body.notes.strip()),
        )
        conn.execute(
            "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
            "VALUES (%s, 'Linked Permit', %s, %s)",
            (permit_id, user["username"], f"{body.relationship} -> {other[2]}"),
        )
        return _get_permit_or_404(conn, permit_id, include_internal=is_mgr)


@router.delete("/{permit_id}/links/{link_id}")
def delete_permit_link(
    permit_id: int,
    link_id: int,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    is_mgr = has_permission(user, "permits.manage")
    with pool.connection() as conn:
        cur = _get_permit_or_404(conn, permit_id, include_internal=is_mgr)
        _check_permit_access(cur, user)
        row = conn.execute(
            "DELETE FROM permit_links WHERE id = %s AND (source_permit_id = %s OR target_permit_id = %s) RETURNING id",
            (link_id, permit_id, permit_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Permit link not found")
        return _get_permit_or_404(conn, permit_id, include_internal=is_mgr)


@router.post("/admin/types", status_code=201)
def create_permit_type(body: PermitTypeIn, _: dict = Depends(require_permission("permits.manage"))):
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Permit type name is required")
    req_fields = _clean_required_fields(body.required_fields) or []
    c_fields = _clean_custom_fields(body.custom_fields) or []
    with pool.connection() as conn:
        row = conn.execute(
            "INSERT INTO permit_types (name, description, sort_order, is_active, kind, expiration_rule, required_fields, custom_fields) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb) "
            "RETURNING id, name, description, sort_order, is_active, kind, expiration_rule, required_fields, custom_fields",
            (name, body.description.strip(), body.sort_order, body.is_active, body.kind, body.expiration_rule, json.dumps(req_fields), json.dumps(c_fields)),
        ).fetchone()
    return {
        "id": row[0],
        "name": row[1],
        "description": row[2],
        "sort_order": row[3],
        "is_active": bool(row[4]),
        "kind": row[5],
        "expiration_rule": row[6],
        "required_fields": list(row[7]) if isinstance(row[7], list) else [],
        "custom_fields": list(row[8]) if isinstance(row[8], list) else [],
    }


@router.patch("/admin/types/{type_id}")
def update_permit_type(type_id: int, body: PermitTypePatch, _: dict = Depends(require_permission("permits.manage"))):
    clean_req = _clean_required_fields(body.required_fields)
    clean_custom = _clean_custom_fields(body.custom_fields)
    with pool.connection() as conn:
        row = conn.execute(
            "UPDATE permit_types SET "
            "name = COALESCE(%s, name), "
            "description = COALESCE(%s, description), "
            "sort_order = COALESCE(%s, sort_order), "
            "is_active = COALESCE(%s, is_active), "
            "kind = COALESCE(%s, kind), "
            "expiration_rule = COALESCE(%s, expiration_rule), "
            "required_fields = COALESCE(%s::jsonb, required_fields), "
            "custom_fields = COALESCE(%s::jsonb, custom_fields) "
            "WHERE id = %s RETURNING id, name, description, sort_order, is_active, kind, expiration_rule, required_fields, custom_fields",
            (
                body.name.strip() if body.name is not None else None,
                body.description.strip() if body.description is not None else None,
                body.sort_order,
                body.is_active,
                body.kind,
                body.expiration_rule,
                json.dumps(clean_req) if clean_req is not None else None,
                json.dumps(clean_custom) if clean_custom is not None else None,
                type_id,
            ),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Permit type not found")
    return {
        "id": row[0],
        "name": row[1],
        "description": row[2],
        "sort_order": row[3],
        "is_active": bool(row[4]),
        "kind": row[5],
        "expiration_rule": row[6],
        "required_fields": list(row[7]) if isinstance(row[7], list) else [],
        "custom_fields": list(row[8]) if isinstance(row[8], list) else [],
    }


@router.delete("/admin/types/{type_id}")
def delete_permit_type(type_id: int, _: dict = Depends(require_permission("permits.manage"))):
    with pool.connection() as conn:
        row = conn.execute("DELETE FROM permit_types WHERE id = %s RETURNING id", (type_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Permit type not found")
    return {"deleted": True, "id": type_id}


@router.post("/admin/uses", status_code=201)
def create_permit_use(body: PermitUseIn, _: dict = Depends(require_permission("permits.manage"))):
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Permit use name is required")
    with pool.connection() as conn:
        row = conn.execute(
            "INSERT INTO permit_uses "
            "(permit_type_id, name, description, fee_amount, requires_plans, requires_coi, requires_survey, sort_order, is_active, gl_account_code) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
            "RETURNING id, permit_type_id, name, description, fee_amount, requires_plans, requires_coi, requires_survey, sort_order, is_active, gl_account_code",
            (
                body.permit_type_id,
                name,
                body.description.strip(),
                body.fee_amount.strip(),
                body.requires_plans,
                body.requires_coi,
                body.requires_survey,
                body.sort_order,
                body.is_active,
                body.gl_account_code.strip(),
            ),
        ).fetchone()
    return {
        "id": row[0], "permit_type_id": row[1], "name": row[2], "description": row[3],
        "fee_amount": row[4], "requires_plans": bool(row[5]), "requires_coi": bool(row[6]),
        "requires_survey": bool(row[7]), "sort_order": row[8], "is_active": bool(row[9]),
        "gl_account_code": row[10],
    }


@router.patch("/admin/uses/{use_id}")
def update_permit_use(use_id: int, body: PermitUsePatch, _: dict = Depends(require_permission("permits.manage"))):
    with pool.connection() as conn:
        row = conn.execute(
            "UPDATE permit_uses SET "
            "permit_type_id = COALESCE(%s, permit_type_id), "
            "name = COALESCE(%s, name), "
            "description = COALESCE(%s, description), "
            "fee_amount = COALESCE(%s, fee_amount), "
            "requires_plans = COALESCE(%s, requires_plans), "
            "requires_coi = COALESCE(%s, requires_coi), "
            "requires_survey = COALESCE(%s, requires_survey), "
            "sort_order = COALESCE(%s, sort_order), "
            "is_active = COALESCE(%s, is_active), "
            "gl_account_code = COALESCE(%s, gl_account_code) "
            "WHERE id = %s "
            "RETURNING id, permit_type_id, name, description, fee_amount, requires_plans, requires_coi, requires_survey, sort_order, is_active, gl_account_code",
            (
                body.permit_type_id,
                body.name.strip() if body.name is not None else None,
                body.description.strip() if body.description is not None else None,
                body.fee_amount.strip() if body.fee_amount is not None else None,
                body.requires_plans,
                body.requires_coi,
                body.requires_survey,
                body.sort_order,
                body.is_active,
                body.gl_account_code.strip() if body.gl_account_code is not None else None,
                use_id,
            ),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Permit use not found")
    return {
        "id": row[0], "permit_type_id": row[1], "name": row[2], "description": row[3],
        "fee_amount": row[4], "requires_plans": bool(row[5]), "requires_coi": bool(row[6]),
        "requires_survey": bool(row[7]), "sort_order": row[8], "is_active": bool(row[9]),
        "gl_account_code": row[10],
    }


@router.delete("/admin/uses/{use_id}")
def delete_permit_use(use_id: int, _: dict = Depends(require_permission("permits.manage"))):
    with pool.connection() as conn:
        row = conn.execute("DELETE FROM permit_uses WHERE id = %s RETURNING id", (use_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Permit use not found")
    return {"deleted": True, "id": use_id}


