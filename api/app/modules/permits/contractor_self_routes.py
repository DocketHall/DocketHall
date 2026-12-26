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

"""A contractor's own registration: signing up, changes and a new Certificate of Insurance."""
from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from psycopg import sql
from psycopg.errors import UniqueViolation

from ... import rate_limit, tenancy
from ...audit import record_audit
from ...auth.config import require_not_demo_mode
from ...auth.roles import has_permission
from ...auth.sessions import require_permission
from ...civic_time import city_today
from ...dates import parse_optional_date
from ...db import pool
from ...mail import send_direct_email, send_notification_email
from ...rows import Conn, Row, returned_row
from .contractor_uploads import store_contractor_document
from .contractors import (
    _CONTRACTOR_COLS,
    attach_contractor_documents,
    refuse_blank_names,
    row_to_contractor,
)
from .models import ContractorSelfPatchIn, ContractorSelfRegisterIn

router = APIRouter()

def _find_user_contractor_row(conn: Conn, user: dict, *, for_update: bool = False) -> Row | None:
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
                (user["id"], row["id"]),
            )
            return row
    return None


def _own_contact_email(user: dict, asked: str | None, current: str) -> str:
    """The address for the city's notices to a contractor who edits their own registration.

    Only the verified address of the account may be put there. An address staff entered stays until then.
    """
    verified = (user.get("email") or "").strip() if user.get("email_verified") else ""
    asked = (asked or "").strip()
    if not asked or asked.lower() == current.lower():
        return current or verified
    if asked.lower() != verified.lower():
        raise HTTPException(
            status_code=400,
            detail="Use the verified email address of your account. To use another one, change and verify it in your account settings first.",
        )
    return verified


@router.get("/contractors/mine")
def get_my_contractor_profile(user: dict = Depends(require_permission("permits.submit", "permits.manage"))):
    """Return the signed-in user's linked contractor registration, if any."""
    with pool.connection() as conn, conn.transaction():
        row = _find_user_contractor_row(conn, user)
        if not row:
            return {"contractor": None}
        c = row_to_contractor(row, city_today(conn))
        if not has_permission(user, "permits.manage"):
            c["notes"] = ""
        attach_contractor_documents(conn, [c])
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
                    " bond_amount, bond_expires_at, status, license_checked, user_id) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'pending', FALSE, %s) "
                    "RETURNING {}"
                ).format(sql.SQL(_CONTRACTOR_COLS)),
                (
                    lic, biz, body.license_type.strip() or "General Contractor",
                    body.contact_name.strip(), _own_contact_email(user, None, ""),
                    body.phone.strip(), body.address.strip(),
                    lic_exp, body.insurance_carrier.strip(), body.insurance_policy_no.strip(), ins_exp,
                    body.bond_amount.strip(), bond_exp, user["id"],
                ),
            ).fetchone()
        except UniqueViolation as exc:
            raise HTTPException(status_code=409, detail=f"Contractor license '{lic}' is already registered") from exc
        c = row_to_contractor(row, city_today(conn))
        attach_contractor_documents(conn, [c])
        record_audit(user["username"], "permits.contractor_self_register", "contractor_licenses", str(c["id"]), f"{lic} ({biz})", conn=conn)
        send_notification_email(
            "permits_submitted",
            f"[DocketHall] New Contractor Registration Pending Review: {biz}",
            f"Contractor {biz} (License {lic}) was submitted by {user['username']} and is pending staff approval.",
            link_path="/app#contractors",
            request=request,
            conn=conn,
            not_to=user.get("email", ""),
        )
        if c["email"]:
            send_direct_email(
                [c["email"]],
                "[DocketHall] We received your contractor registration",
                f"We received the contractor registration for {biz} (license {lic}). "
                "City staff will review it, and we will email you when it is approved.\n\n"
                "If you have not sent your Certificate of Insurance yet, open your registration and select Upload COI.",
                link_path="/app/my-account/contractor",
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
    refuse_blank_names(body.license_number, body.business_name)
    with pool.connection() as conn, conn.transaction():
        cur = _find_user_contractor_row(conn, user, for_update=True)
        if not cur:
            raise HTTPException(status_code=404, detail="No contractor registration linked to your account")
        cur_status = (cur["status"] or "").strip().lower()
        if cur_status in ("revoked", "suspended"):
            raise HTTPException(
                status_code=403,
                detail=f"Your contractor registration is {cur_status} and cannot be modified online; please contact City Hall for reinstatement.",
            )
        lic_exp = parse_optional_date(body.license_expires_at, "License expiration date must be YYYY-MM-DD") if body.license_expires_at is not None else cur["license_expires_at"]
        ins_exp = parse_optional_date(body.insurance_expires_at, "Insurance expiration date must be YYYY-MM-DD") if body.insurance_expires_at is not None else cur["insurance_expires_at"]
        bond_exp = parse_optional_date(body.bond_expires_at, "Bond expiration date must be YYYY-MM-DD") if body.bond_expires_at is not None else cur["bond_expires_at"]
        compliance_changed = any([
            body.license_number is not None and body.license_number.strip() != (cur["license_number"] or ""),
            body.business_name is not None and body.business_name.strip() != (cur["business_name"] or ""),
            body.license_type is not None and body.license_type.strip() != (cur["license_type"] or ""),
            body.license_expires_at is not None and lic_exp != cur["license_expires_at"],
            body.insurance_carrier is not None and body.insurance_carrier.strip() != (cur["insurance_carrier"] or ""),
            body.insurance_policy_no is not None and body.insurance_policy_no.strip() != (cur["insurance_policy_no"] or ""),
            body.insurance_expires_at is not None and ins_exp != cur["insurance_expires_at"],
            body.bond_amount is not None and body.bond_amount.strip() != (cur["bond_amount"] or ""),
            body.bond_expires_at is not None and bond_exp != cur["bond_expires_at"],
        ])
        next_status = "pending" if compliance_changed else cur["status"]
        other_license = body.license_number is not None and body.license_number.strip().lower() != (cur["license_number"] or "").lower()
        contact_email = _own_contact_email(user, body.email, (cur["email"] or "").strip())
        try:
            row = conn.execute(
                sql.SQL(
                    "UPDATE contractor_licenses SET "
                    "license_number = COALESCE(%s, license_number), "
                    "business_name = COALESCE(%s, business_name), "
                    "license_type = COALESCE(%s, license_type), "
                    "contact_name = COALESCE(%s, contact_name), "
                    "email = %s, "
                    "phone = COALESCE(%s, phone), "
                    "address = COALESCE(%s, address), "
                    "license_expires_at = %s, "
                    "insurance_carrier = COALESCE(%s, insurance_carrier), "
                    "insurance_policy_no = COALESCE(%s, insurance_policy_no), "
                    "insurance_expires_at = %s, "
                    "bond_amount = COALESCE(%s, bond_amount), "
                    "bond_expires_at = %s, "
                    "status = %s, "
                    "license_checked = license_checked AND NOT %s, "
                    "updated_at = now() "
                    "WHERE id = %s "
                    "RETURNING {}"
                ).format(sql.SQL(_CONTRACTOR_COLS)),
                (
                    body.license_number.strip() if body.license_number is not None else None,
                    body.business_name.strip() if body.business_name is not None else None,
                    body.license_type.strip() if body.license_type is not None else None,
                    body.contact_name.strip() if body.contact_name is not None else None,
                    contact_email,
                    body.phone.strip() if body.phone is not None else None,
                    body.address.strip() if body.address is not None else None,
                    lic_exp,
                    body.insurance_carrier.strip() if body.insurance_carrier is not None else None,
                    body.insurance_policy_no.strip() if body.insurance_policy_no is not None else None,
                    ins_exp,
                    body.bond_amount.strip() if body.bond_amount is not None else None,
                    bond_exp,
                    next_status,
                    other_license,
                    cur["id"],
                ),
            ).fetchone()
        except Exception as exc:
            if "unique" in str(exc).lower():
                raise HTTPException(status_code=409, detail="That license number is already registered") from exc
            raise
        c = row_to_contractor(row, city_today(conn))
        if not has_permission(user, "permits.manage"):
            c["notes"] = ""
        attach_contractor_documents(conn, [c])
        record_audit(user["username"], "permits.contractor_self_update", "contractor_licenses", str(c["id"]), f"{c['license_number']} (status={next_status})", conn=conn)
        if compliance_changed:
            can_email = True
            if rate_limit.is_rate_limiting_enabled():
                tenant = (tenancy.get_current_tenant_slug() or "default").lower().strip()
                can_email, _, _ = rate_limit.rate_limiter.check("contractor_coi_email", f"{tenant}:{c['id']}", 2, 3600)
            if can_email:
                send_notification_email(
                    "permits_submitted",
                    f"[DocketHall] Contractor Registration Updated (Pending Review): {c['business_name']}",
                    f"Contractor {c['business_name']} ({c['license_number']}) updated license/insurance details and is pending review.",
                    link_path="/app#contractors",
                    request=request,
                    conn=conn,
                    not_to=user.get("email", ""),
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
    # audit-exempt: store_contractor_document calls record_audit()
    require_not_demo_mode("Uploading contractor COI")
    def _find_contractor_preflight() -> int:
        with pool.connection() as conn, conn.transaction():
            cur = _find_user_contractor_row(conn, user)
            if not cur:
                raise HTTPException(status_code=404, detail="No contractor registration linked to your account")
            cur_status = (cur["status"] or "").strip().lower()
            if cur_status in ("revoked", "suspended"):
                raise HTTPException(
                    status_code=403,
                    detail=f"Your contractor registration is {cur_status} and cannot be updated online; please contact City Hall for reinstatement.",
                )
            cid_val = cur["id"]
            doc_cnt = returned_row(conn.execute(
                "SELECT COUNT(*) FROM contractor_documents WHERE contractor_id = %s",
                (cid_val,),
            ))[0]
            if doc_cnt >= MAX_SELF_CONTRACTOR_DOCS:
                raise HTTPException(
                    status_code=400,
                    detail=f"Maximum of {MAX_SELF_CONTRACTOR_DOCS} uploaded documents per contractor reached",
                )
            return cid_val

    cid = await run_in_threadpool(_find_contractor_preflight)
    c = await store_contractor_document(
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

    can_email = True
    if rate_limit.is_rate_limiting_enabled():
        tenant = (tenancy.get_current_tenant_slug() or "default").lower().strip()
        can_email, _, _ = rate_limit.rate_limiter.check("contractor_coi_email", f"{tenant}:{cid}", 2, 3600)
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
