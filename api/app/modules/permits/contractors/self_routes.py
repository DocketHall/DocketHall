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
from fastapi import APIRouter, Depends, File, UploadFile

from ....refusals import Conflict, NotFound, Refusal
from ....values.money import read_cents
from ....audit import record_audit
from ....auth.config import require_not_demo_mode
from ....auth.roles import has_permission
from ....auth.sessions import in_person, require_permission
from ....values.civic_time import city_today
from ....values.dates import parse_optional_date
from ....db import pool
from ....messages.mail import send_direct_email, send_notification_email
from ....db.rows import Conn, Row
from . import queries
from .changes import may_email_staff_about, refuse_barred_contractor, save_contractor, typed_changes, unused_license_number
from .uploads import store_contractor_document
from .licenses import (
    ask_before_back_to_review,
    attach_contractor_documents,
    row_to_contractor,
)
from ..models import ContractorSelfPatchIn, ContractorSelfRegisterIn
from ..links import staff_contractor_link
from ....text.words import in_sentence
from ..staff_answers import MyContractorOut

router = APIRouter()

# What staff looked at when they approved the registration. A change to any of these waits for them again.
_REVIEWED_AGAIN = {
    "license_number", "business_name", "license_type", "license_expires_at",
    "insurance_carrier", "insurance_policy_no", "insurance_expires_at", "bond_amount_cents", "bond_expires_at",
}


def _find_user_contractor_row(conn: Conn, user: dict, *, for_update: bool = False) -> Row | None:
    """Look up the contractor_licenses row linked to `user` by user_id, or by verified email when they are here themselves."""
    of_user = queries.lock_contractor_of_user if for_update else queries.contractor_of_user
    row = of_user(conn, user["id"])
    if row:
        return row
    u_email = (user.get("email") or "").strip()
    if u_email and user.get("email_verified") and in_person(user):
        unclaimed = queries.lock_unclaimed_contractor if for_update else queries.unclaimed_contractor
        row = unclaimed(conn, u_email)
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
        raise Refusal(
            "Use the verified email address of your account. To use another one, change and verify it in your account settings first.",
        )
    return verified


@router.get("/contractors/mine", response_model=MyContractorOut, response_model_exclude_unset=True)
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


@router.post("/contractors/mine", status_code=201, response_model=MyContractorOut, response_model_exclude_unset=True)
def self_register_contractor(
    body: ContractorSelfRegisterIn,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    """Allow a contractor account to submit a new contractor registration (pending staff approval)."""
    require_not_demo_mode("Registering contractor profiles")
    lic = body.license_number
    biz = body.business_name
    lic_exp = parse_optional_date(body.license_expires_at, "License expiration date must be YYYY-MM-DD")
    ins_exp = parse_optional_date(body.insurance_expires_at, "Insurance expiration date must be YYYY-MM-DD")
    bond_exp = parse_optional_date(body.bond_expires_at, "Bond expiration date must be YYYY-MM-DD")

    with pool.connection() as conn, conn.transaction():
        existing = _find_user_contractor_row(conn, user)
        if existing:
            raise Conflict("Your account already has a contractor registration")
        with unused_license_number():
            row = queries.insert_contractor(conn, {
                "license_number": lic,
                "business_name": biz,
                "license_type": body.license_type.strip() or "General Contractor",
                "contact_name": body.contact_name.strip(),
                "email": _own_contact_email(user, None, ""),
                "phone": body.phone,
                "address": body.address.strip(),
                "license_expires_at": lic_exp,
                "insurance_carrier": body.insurance_carrier.strip(),
                "insurance_policy_no": body.insurance_policy_no.strip(),
                "insurance_expires_at": ins_exp,
                "bond_amount_cents": read_cents(body.bond_amount),
                "bond_expires_at": bond_exp,
                "status": "pending",
                "license_checked": False,
                "user_id": user["id"],
            })
        c = row_to_contractor(row, city_today(conn))
        attach_contractor_documents(conn, [c])
        record_audit(user["username"], "permits.contractor_self_register", "contractor_licenses", str(c["id"]), f"{lic} ({biz})", conn=conn)
        send_notification_email(
            "permits_submitted",
            f"New Contractor Registration Pending Review: {biz}",
            f"Contractor {biz} (License {lic}) was submitted by {user['username']} and is pending staff approval.",
            link_path=f"/app{staff_contractor_link(c['id'])}",
            conn=conn,
            actor=user["username"],
        )
        if c["email"]:
            send_direct_email(
                [c["email"]],
                "We received your contractor registration",
                f"We received the contractor registration for {biz} (license {lic}). "
                "City staff will review it, and we will email you when it is approved.\n\n"
                "If you have not sent your Certificate of Insurance yet, open your registration and select Upload COI.",
                link_path="/app/my-account/contractor",
                conn=conn,
            )
    return {"contractor": c}


@router.patch("/contractors/mine", response_model=MyContractorOut, response_model_exclude_unset=True)
def update_my_contractor_profile(
    body: ContractorSelfPatchIn,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    """Allow a contractor to update their registration; compliance-sensitive changes move status to pending."""
    require_not_demo_mode("Updating contractor profiles")
    with pool.connection() as conn, conn.transaction():
        cur = _find_user_contractor_row(conn, user, for_update=True)
        if not cur:
            raise NotFound("No contractor registration linked to your account")
        refuse_barred_contractor(cur["status"])
        changes = typed_changes(body)
        compliance_changed = any(changes[field] != cur[field] for field in changes.keys() & _REVIEWED_AGAIN)
        if compliance_changed:
            changes["status"] = "pending"
        if changes.get("license_number", cur["license_number"]).lower() != cur["license_number"].lower():
            changes["license_checked"] = False
        changes["email"] = _own_contact_email(user, body.email, cur["email"].strip())
        row = save_contractor(conn, cur["id"], changes, by_contractor=True)
        if compliance_changed:
            ask_before_back_to_review(cur, "these changes")  # after everything that could refuse the change
        c = row_to_contractor(row, city_today(conn))
        if not has_permission(user, "permits.manage"):
            c["notes"] = ""
        attach_contractor_documents(conn, [c])
        record_audit(user["username"], "permits.contractor_self_update", "contractor_licenses", str(c["id"]), f"{c['license_number']} ({in_sentence('contractor_status', c['status'])})", conn=conn)
        if compliance_changed and may_email_staff_about(c["id"]):
            send_notification_email(
                "permits_submitted",
                f"Contractor Registration Updated (Pending Review): {c['business_name']}",
                f"Contractor {c['business_name']} ({c['license_number']}) updated license/insurance details and is pending review.",
                link_path=f"/app{staff_contractor_link(c['id'])}",
                conn=conn,
                actor=user["username"],
            )
    return {"contractor": c}


MAX_SELF_CONTRACTOR_DOCS = 20


@router.post(
    "/contractors/mine/coi", status_code=201, response_model=MyContractorOut, response_model_exclude_unset=True,
)
def upload_my_contractor_coi(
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
                raise NotFound("No contractor registration linked to your account")
            refuse_barred_contractor(cur["status"])
            cid_val = cur["id"]
            if queries.count_documents(conn, cid_val) >= MAX_SELF_CONTRACTOR_DOCS:
                raise Refusal(f"Maximum of {MAX_SELF_CONTRACTOR_DOCS} uploaded documents per contractor reached")
            ask_before_back_to_review(cur, "this insurance certificate")
            return cid_val

    cid = _find_contractor_preflight()
    c = store_contractor_document(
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
        send_notification_email(
            "permits_submitted",
            f"Contractor COI Uploaded (Pending Review): {c['business_name']}",
            f"Contractor {c['business_name']} ({c['license_number']}) uploaded a new Certificate of Insurance for verification.",
            link_path=f"/app{staff_contractor_link(cid)}",
            actor=user["username"],
        )
    return {"contractor": c}
