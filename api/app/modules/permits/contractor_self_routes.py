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
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from psycopg import sql
from psycopg.errors import UniqueViolation

from ...audit import record_audit
from ...auth.config import require_not_demo_mode
from ...auth.roles import has_permission
from ...auth.sessions import require_permission
from ...civic_time import city_today
from ...dates import parse_optional_date
from ...db import pool
from ...mail import send_direct_email, send_notification_email
from ...rows import Conn, Row, returned_row
from .contractor_changes import may_email_staff_about, refuse_barred_contractor, save_contractor, typed_changes
from .contractor_uploads import store_contractor_document
from .contractors import (
    _CONTRACTOR_COLS,
    attach_contractor_documents,
    refuse_blank_names,
    row_to_contractor,
)
from .models import ContractorSelfPatchIn, ContractorSelfRegisterIn

router = APIRouter()

# What staff looked at when they approved the registration. A change to any of these waits for them again.
_REVIEWED_AGAIN = {
    "license_number", "business_name", "license_type", "license_expires_at",
    "insurance_carrier", "insurance_policy_no", "insurance_expires_at", "bond_amount", "bond_expires_at",
}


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
            return save_contractor(conn, row["id"], {"user_id": user["id"]})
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
            link_path=f"/app#contractors?edit=contractor-{c['id']}",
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
                conn=conn,
            )
    return {"contractor": c}


@router.patch("/contractors/mine")
def update_my_contractor_profile(
    body: ContractorSelfPatchIn,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    """Allow a contractor to update their registration; compliance-sensitive changes move status to pending."""
    require_not_demo_mode("Updating contractor profiles")
    refuse_blank_names(body.license_number, body.business_name)
    with pool.connection() as conn, conn.transaction():
        cur = _find_user_contractor_row(conn, user, for_update=True)
        if not cur:
            raise HTTPException(status_code=404, detail="No contractor registration linked to your account")
        refuse_barred_contractor(cur["status"])
        changes = typed_changes(body)
        compliance_changed = any(changes[field] != cur[field] for field in changes.keys() & _REVIEWED_AGAIN)
        if compliance_changed:
            changes["status"] = "pending"
        if changes.get("license_number", cur["license_number"]).lower() != cur["license_number"].lower():
            changes["license_checked"] = False
        changes["email"] = _own_contact_email(user, body.email, cur["email"].strip())
        row = save_contractor(conn, cur["id"], changes)
        c = row_to_contractor(row, city_today(conn))
        if not has_permission(user, "permits.manage"):
            c["notes"] = ""
        attach_contractor_documents(conn, [c])
        record_audit(user["username"], "permits.contractor_self_update", "contractor_licenses", str(c["id"]), f"{c['license_number']} (status={c['status']})", conn=conn)
        if compliance_changed and may_email_staff_about(c["id"]):
            send_notification_email(
                "permits_submitted",
                f"[DocketHall] Contractor Registration Updated (Pending Review): {c['business_name']}",
                f"Contractor {c['business_name']} ({c['license_number']}) updated license/insurance details and is pending review.",
                link_path=f"/app#contractors?edit=contractor-{c['id']}",
                conn=conn,
                not_to=user.get("email", ""),
            )
    return {"contractor": c}


MAX_SELF_CONTRACTOR_DOCS = 20


@router.post("/contractors/mine/coi", status_code=201)
async def upload_my_contractor_coi(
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
            refuse_barred_contractor(cur["status"])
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

    if may_email_staff_about(cid):
        await run_in_threadpool(
            send_notification_email,
            "permits_submitted",
            f"[DocketHall] Contractor COI Uploaded (Pending Review): {c['business_name']}",
            f"Contractor {c['business_name']} ({c['license_number']}) uploaded a new Certificate of Insurance for verification.",
            link_path=f"/app#contractors?edit=contractor-{cid}",
        )
    return {"contractor": c}
