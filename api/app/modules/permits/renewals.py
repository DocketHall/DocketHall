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

"""Renewing one permit, and generating recurring renewals."""
import json
import re
import uuid
from fastapi import APIRouter, Depends, HTTPException, Request, Query
from pydantic import BaseModel, Field, field_validator
from datetime import timedelta

from ...civic_time import city_today
from ...audit import record_audit
from ...auth.roles import has_permission
from ...auth.config import require_not_demo_mode, is_demo_mode
from ...auth.sessions import require_permission
from ...db import pool
from ...payments.bill_queries import insert_bill_if_new
from ...mail import send_direct_email, send_notification_email
from ...registry import is_feature_enabled, is_module_enabled, permit_types_sold_by_modules, permits_sold_by_modules
from .sold_permits import refuse_if_sold_by_module
from .related_records import revoked_renewals
from .notices import (
    applicant_notice_allowed,
    build_payment_context,
    card_payments_on,
    emailed_instructions,
    resolve_applicant_email,
    escrow_notice,
)
from .licensing_staff import require_licensing_staff
from .loading import check_permit_access, get_permit_or_404, load_settings
from . import applications
from .applications import validate_submission_fields
from .schema import FAILED_RENEWAL_STATUSES, FINISHED_PERMIT_STATUSES
from .workflow_routes import send_review_request_email
from ...money import format_cents, parse_fee_cents
from ...rows import Conn, returned_row
from ...dates import in_words

permit_router = APIRouter()
router = APIRouter()


_RENEWABLE_PERMIT_STATUSES = frozenset({"approved", "issued", "closed", "expired"})
# A renewal that never took effect leaves the permit due. A closed or expired renewal did take effect.
# A revoked one is left out on purpose: a revocation is final, so the holder gets no reminder and no new bill
# for the permit it renewed, and only staff can start another renewal of it.


@permit_router.post("/{permit_id}/renew", status_code=201)
def renew_permit(
    permit_id: int,
    request: Request,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    """Clone an existing permit or annual license into a fresh renewal application."""

    with pool.connection() as conn, conn.transaction():
        src = get_permit_or_404(conn, permit_id)
        check_permit_access(src, user)
        if (src.get("status") or "").strip().lower() not in _RENEWABLE_PERMIT_STATUSES:
            raise HTTPException(
                status_code=400,
                detail="Only approved, issued, closed, or expired permits can be renewed",
            )
        refuse_if_sold_by_module(conn, src.get("permit_type_id"))
        conn.execute("SELECT id FROM permits WHERE id = %s FOR UPDATE", (permit_id,))
        if not has_permission(user, "permits.manage") and revoked_renewals(conn, [permit_id]):
            raise HTTPException(status_code=403, detail="The renewal of this permit was revoked. Contact City Hall to renew it.")
        existing_renewal = conn.execute(
            "SELECT id, permit_number FROM permits "
            "WHERE renewed_from_id = %s AND status <> ALL(%s) "
            "LIMIT 1",
            (permit_id, list(FINISHED_PERMIT_STATUSES)),
        ).fetchone()
        if existing_renewal:
            raise HTTPException(
                status_code=409,
                detail=f"An active renewal ({existing_renewal['permit_number']}) already exists for this permit",
            )
        t_row = conn.execute(
            "SELECT id, name, kind, required_fields, custom_fields, workflow_template, "
            "       pricing_mode, base_fee_cents, state_surcharge_cents, auto_issue_on_payment "
            "FROM permit_types WHERE id = %s AND is_active = TRUE",
            (src.get("permit_type_id"),),
        ).fetchone()
        if not t_row:
            raise HTTPException(status_code=400, detail="Selected permit type is no longer active")
        u_row = conn.execute(
            "SELECT id, name, fee_amount, upfront_fee_cents, escrow_cents FROM permit_uses "
            "WHERE id = %s AND permit_type_id = %s AND is_active = TRUE",
            (src.get("permit_use_id"), src.get("permit_type_id")),
        ).fetchone()
        if not u_row:
            raise HTTPException(status_code=400, detail="Selected permit use is no longer active")

        custom_data = validate_submission_fields(t_row, src)
        fee_val = u_row["fee_amount"] or src.get("fee_amount") or ""

        year = city_today(conn).year
        temp_num = f"PRM-{year}-{uuid.uuid4().hex[:8].upper()}"
        row = returned_row(conn.execute(
            "INSERT INTO permits "
            "(permit_number, applicant_user_id, applicant_username, "
            " permit_type_id, permit_use_id, permit_type_name, permit_use_name, "
            " applicant_name, applicant_email, applicant_phone, "
            " property_address, building_name, suite_name, parcel_id, owner_name, "
            " contractor_id, contractor_name, contractor_license, project_description, estimated_value, "
            " accepted_terms, status, fee_amount, permit_kind, project_name, custom_data, renewed_from_id) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'submitted', %s, %s, %s, %s::jsonb, %s) "
            "RETURNING id",
            (
                temp_num,
                src["applicant_user_id"] or user["id"],
                src["applicant_username"] or user["username"],
                t_row["id"],
                u_row["id"],
                t_row["name"],
                u_row["name"],
                src["applicant_name"],
                src["applicant_email"],
                src["applicant_phone"],
                src["property_address"],
                src["building_name"],
                src["suite_name"],
                src["parcel_id"],
                src["owner_name"],
                src.get("contractor_id"),
                src["contractor_name"],
                src["contractor_license"],
                src["project_description"],
                src["estimated_value"],
                bool(src.get("accepted_terms")),
                fee_val,
                t_row["kind"] or "construction",
                src.get("project_name") or "",
                json.dumps(custom_data),
                permit_id,
            ),
        ))
        new_id = row["id"]
        final_num = f"PRM-{year}-{new_id:04d}"
        conn.execute(
            "UPDATE permits n SET permit_number = %s, parcel_verified_by = s.parcel_verified_by, "
            "applicant_email_set_by = s.applicant_email_set_by FROM permits s WHERE n.id = %s AND s.id = %s",
            (final_num, new_id, permit_id),
        )
        initial_reviewer_emails = applications.finalize_permit_submission(
            conn,
            new_id,
            t_row,
            u_row,
            user,
            contractor_id=src.get("contractor_id"),
            contractor_license=src.get("contractor_license") or "",
        )
        conn.execute(
            "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
            "VALUES (%s, 'Renewal Submitted', %s, %s)",
            (new_id, user["username"], f"Renewed from {src['permit_number']}"),
        )
        record_audit(user["username"], "permits.renewed", "permits", str(new_id), f"Renewed from {src['permit_number']}", conn=conn)
        result = get_permit_or_404(conn, new_id, include_internal=has_permission(user, "permits.manage"))
        applicant_email = resolve_applicant_email(conn, result)
        pay_ctx = build_payment_context(conn, result)
        for r_email, r_dept in initial_reviewer_emails:
            send_review_request_email(
                r_email,
                r_dept,
                result,
                user["username"],
                request=request,
                conn=conn,
            )
        send_notification_email(
            "permits_submitted",
            f"[DocketHall] Renewal Application {final_num} (from {src['permit_number']})",
            f"Renewal {final_num} ({t_row['name']} — {u_row['name']}) was submitted by {user['username']}.",
            link_path=f"/app#permits-review/{new_id}",
            request=request,
            conn=conn,
            not_to=(user.get("email", ""), *(address for address, _ in initial_reviewer_emails)),
        )
        if applicant_email and applicant_notice_allowed(applicant_email):
            email_body = (
                f"Your renewal application {final_num} ({t_row['name']} — {u_row['name']}) "
                f"from {src['permit_number']} has been received and is now in 'submitted' status."
            )
            if pay_ctx["payable"]:
                email_body += f"\n\nFee Amount: {result['fee_amount']}"
                if pay_ctx["pay_url"] and not pay_ctx["stripe_enabled"]:
                    email_body += f"\nPay online: {pay_ctx['pay_url']}"
            email_body += escrow_notice(result)
            send_direct_email(
                [applicant_email],
                f"[DocketHall] Renewal Application Received: {final_num}",
                email_body,
                link_path=f"/app#my-permits/{new_id}",
                request=request,
                conn=conn,
            )
    return result


_POSITIVE_FEE_RE = re.compile(r"^\$?\s*\d[\d,]*(?:\.\d{1,2})?$")


def _validate_positive_fee(raw: str) -> str:
    cleaned = (raw or "").strip()
    if not cleaned or not _POSITIVE_FEE_RE.match(cleaned):
        raise ValueError("Fee must be a positive dollar amount (e.g. 100.00)")
    cents = int(round(float(cleaned.lstrip("$").replace(",", "").strip()) * 100))
    if cents <= 0:
        raise ValueError("Fee must be greater than $0.00")
    return f"${cents / 100:.2f}"


class RenewalsGenerateIn(BaseModel):
    days_ahead: int = Field(default=60, ge=1, le=365)
    default_license_fee: str = Field(default="100.00", max_length=500)
    default_compliance_fee: str = Field(default="75.00", max_length=500)
    default_contractor_fee: str = Field(default="100.00", max_length=500)
    send_emails: bool = True

    @field_validator("default_license_fee", "default_compliance_fee", "default_contractor_fee")
    @classmethod
    def _validate_fee(cls, v: str) -> str:
        return _validate_positive_fee(v)


# Items that lapsed longer ago than this are treated as abandoned and are not billed.
_RENEWAL_LOOKBACK_DAYS = 90


def _collect_upcoming_renewals(conn: Conn, days_ahead: int = 60) -> list[dict]:
    today = city_today(conn)
    cutoff = today + timedelta(days=max(1, min(days_ahead, 365)))
    earliest = today - timedelta(days=_RENEWAL_LOOKBACK_DAYS)
    items: list[dict] = []

    # 1. Expiring annual licenses. Construction permits expire too, but they are not renewed yearly.
    # Nor are those that came with a purchase: the holder buys again when sales reopen.
    p_rows = conn.execute(
        "SELECT id, permit_number, permit_type_name, permit_kind, applicant_name, applicant_email, "
        "       property_address, fee_amount, expires_at "
        "FROM permits "
        "WHERE permit_kind = 'annual_license' AND expires_at BETWEEN %s AND %s AND status IN ('approved', 'issued') "
        "AND NOT EXISTS (SELECT 1 FROM permits n WHERE n.renewed_from_id = permits.id AND n.status <> ALL(%s)) "
        "AND NOT permits.id = ANY(%s) "
        "AND (permit_type_id IS NULL OR NOT permit_type_id = ANY(%s)) "
        "ORDER BY expires_at ASC, id ASC",
        (earliest, cutoff, list(FAILED_RENEWAL_STATUSES), list(permits_sold_by_modules(conn)), list(permit_types_sold_by_modules(conn))),
    ).fetchall()
    for r in p_rows:
        exp_d = r["expires_at"]
        yr = exp_d.year if exp_d else today.year
        items.append({
            "category": "business_license",
            "category_label": "Annual License",
            "source_id": r["id"],
            "reference": r["permit_number"],
            "bill_reference": f"REN-LIC-{r['id']}-{yr}",
            "bill_type": "license",
            "entity_name": r["applicant_name"] or r["permit_type_name"] or "License Holder",
            "email": resolve_applicant_email(conn, {"id": r["id"], "applicant_email": r["applicant_email"]}),
            "address": r["property_address"] or "",
            "description": f"Annual Renewal: {r['permit_type_name'] or r['permit_number']}",
            "suggested_fee": (r["fee_amount"] or "").strip(),
            "expires_at": exp_d.isoformat() if exp_d else "",
            "days_remaining": (exp_d - today).days if exp_d else 0,
        })

    # 2. Recurring Rental & Fire Compliance Inspections
    c_rows = conn.execute(
        "SELECT id, program_type, property_address, owner_name, local_agent_name, local_agent_email, next_inspection_date "
        "FROM recurring_compliance_programs "
        "WHERE status = 'active' AND next_inspection_date BETWEEN %s AND %s "
        "ORDER BY next_inspection_date ASC, id ASC",
        (earliest, cutoff),
    ).fetchall()
    for r in c_rows:
        exp_d = r["next_inspection_date"]
        yr = exp_d.year if exp_d else today.year
        items.append({
            "category": "compliance_program",
            "category_label": f"{r['program_type']} Inspection",
            "source_id": r["id"],
            "reference": f"COMP-{r['id']}",
            "bill_reference": f"REN-COMP-{r['id']}-{yr}",
            "bill_type": "misc",
            "entity_name": r["local_agent_name"] or r["owner_name"] or "Property Owner",
            "email": (r["local_agent_email"] or "").strip(),
            "address": r["property_address"] or "",
            "description": f"{r['program_type']} Inspection Renewal — {r['property_address']}",
            "suggested_fee": "",
            "expires_at": exp_d.isoformat() if exp_d else "",
            "days_remaining": (exp_d - today).days if exp_d else 0,
        })

    # 3. Contractor Registrations
    ctr_rows = conn.execute(
        "SELECT id, license_number, business_name, contact_name, email, address, license_expires_at "
        "FROM contractor_licenses "
        "WHERE status IN ('active', 'expired') AND license_expires_at BETWEEN %s AND %s "
        "ORDER BY license_expires_at ASC, id ASC",
        (earliest, cutoff),
    ).fetchall()
    for r in ctr_rows:
        exp_d = r["license_expires_at"]
        yr = exp_d.year if exp_d else today.year
        items.append({
            "category": "contractor",
            "category_label": "Contractor Registration",
            "source_id": r["id"],
            "reference": r["license_number"],
            "bill_reference": f"REN-CTR-{r['id']}-{yr}",
            "bill_type": "license",
            "entity_name": r["business_name"] or r["contact_name"] or "Contractor",
            "email": (r["email"] or "").strip(),
            "address": r["address"] or "",
            "description": f"Contractor Registration Renewal ({r['license_number']} — {r['business_name']})",
            "suggested_fee": "",
            "expires_at": exp_d.isoformat() if exp_d else "",
            "days_remaining": (exp_d - today).days if exp_d else 0,
        })

    # Attach existing bill status if municipal_bills table exists
    has_bills = conn.execute("SELECT to_regclass('municipal_bills')").fetchone()
    if has_bills and has_bills[0] and items:
        refs = [it["bill_reference"] for it in items]
        b_rows = conn.execute(
            "SELECT reference_number, payment_status, amount_due_cents FROM municipal_bills WHERE reference_number = ANY(%s)",
            (refs,),
        ).fetchall()
        b_map = {br["reference_number"]: {"payment_status": br["payment_status"], "amount_due": format_cents(br["amount_due_cents"])} for br in b_rows}
        for it in items:
            b = b_map.get(it["bill_reference"])
            it["bill_exists"] = b is not None
            it["payment_status"] = b["payment_status"] if b else ""
            it["bill_amount"] = b["amount_due"] if b else ""
    else:
        for it in items:
            it["bill_exists"] = False
            it["payment_status"] = ""
            it["bill_amount"] = ""

    items.sort(key=lambda x: (x["days_remaining"], x["category"], x["reference"]))
    return items


def _visible_renewals(items: list[dict]) -> list[dict]:
    """Renewals of the licensing features that are on."""
    features = {"compliance_program": "compliance_programs", "contractor": "contractors"}
    return [
        it for it in items
        if it["category"] not in features or is_feature_enabled("licensing", features[it["category"]])
    ]


def run_recurring_renewals(
    days_ahead: int = 60,
    *,
    default_license_fee: str = "100.00",
    default_compliance_fee: str = "75.00",
    default_contractor_fee: str = "100.00",
    send_emails: bool = True,
    actor_username: str = "system",
    request: Request | None = None,
) -> dict:
    if not is_module_enabled("permits") or is_demo_mode():
        return {
            "days_ahead": days_ahead,
            "total_upcoming": 0,
            "created_bills": 0,
            "skipped_existing": 0,
            "emailed": 0,
            "items": [],
        }
    pending_emails: list[tuple[str, str, str]] = []
    with pool.connection() as conn, conn.transaction():
        items = _collect_upcoming_renewals(conn, days_ahead=days_ahead)
        # A renewal is paid as a bill, by card when the city takes cards.
        # harmless: the note is only used when an email is sent about an item
        pay_note = (
            emailed_instructions(conn, load_settings(conn), card_payments=card_payments_on(conn))
            if send_emails and items else ""
        )
        has_bills = conn.execute("SELECT to_regclass('municipal_bills')").fetchone()
        bills_ok = bool(has_bills and has_bills[0])
        created_bills = 0
        skipped_existing = 0
        emailed = 0
        fee_defaults = {
            "business_license": default_license_fee.strip() or "100.00",
            "compliance_program": default_compliance_fee.strip() or "75.00",
            "contractor": default_contractor_fee.strip() or "100.00",
        }
        for it in items:
            raw_amt = it["suggested_fee"] or fee_defaults.get(it["category"], "$100.00")
            amt = raw_amt.strip()
            if amt and not amt.startswith("$"):
                amt = f"${amt}"
            if it["bill_exists"]:
                skipped_existing += 1
                continue
            if bills_ok:
                inserted = insert_bill_if_new(conn, {
                    "reference_number": it["bill_reference"],
                    "bill_type": it["bill_type"],
                    "account_number": it["reference"],
                    "payer_name": it["entity_name"],
                    "payer_email": it["email"],
                    "service_address": it["address"],
                    "description": it["description"],
                    # What checkout would charge for this fee text; no amount when it names none.
                    "amount_due_cents": parse_fee_cents(amt) or None,
                    "due_date": it["expires_at"],
                    "created_by": actor_username,
                })
                if not inserted:
                    skipped_existing += 1
                    continue
                created_bills += 1
                it["bill_exists"] = True
                it["payment_status"] = "unpaid"
                it["bill_amount"] = amt

            if send_emails and bills_ok and it["email"]:
                pending_emails.append((
                    it["email"],
                    f"[DocketHall] Renewal Notice & Payment Link — {it['reference']}",
                    f"Hello {it['entity_name']},\n\n"
                    f"Your {it['category_label']} ({it['reference']}) is due for renewal on {in_words(it['expires_at'])}.\n"
                    f"- Description: {it['description']}\n"
                    f"- Renewal Fee: {amt}\n"
                    f"- Payment Reference #: {it['bill_reference']}\n\n"
                    f"To pay, sign in to My Account with this email address ({it['email']}) and open this bill, "
                    "or contact City Hall and quote the Payment Reference #."
                    + (f"\n\n{pay_note}" if pay_note else ""),
                ))
        for recipient, subject, body_txt in pending_emails:
            if send_direct_email([recipient], subject, body_txt, link_path="/app/my-account", request=request, conn=conn):
                emailed += 1

    return {
        "days_ahead": days_ahead,
        "total_upcoming": len(items),
        "created_bills": created_bills,
        "skipped_existing": skipped_existing,
        "emailed": emailed,
        "items": items,
    }


@router.get("/renewals/upcoming")
def list_upcoming_renewals(
    days: int = Query(60, ge=1, le=365),
    _: dict = Depends(require_licensing_staff),
):
    with pool.connection() as conn:
        items = _visible_renewals(_collect_upcoming_renewals(conn, days_ahead=days))
    return {
        "days_ahead": days,
        "summary": {
            "total": len(items),
            "business_licenses": sum(1 for i in items if i["category"] == "business_license"),
            "compliance_programs": sum(1 for i in items if i["category"] == "compliance_program"),
            "contractors": sum(1 for i in items if i["category"] == "contractor"),
        },
        "items": items,
    }


@router.post("/renewals/generate")
def generate_recurring_renewals(
    body: RenewalsGenerateIn,
    request: Request,
    user: dict = Depends(require_licensing_staff),
):
    require_not_demo_mode("Generating recurring renewals")
    res = run_recurring_renewals(
        days_ahead=body.days_ahead,
        default_license_fee=body.default_license_fee,
        default_compliance_fee=body.default_compliance_fee,
        default_contractor_fee=body.default_contractor_fee,
        send_emails=body.send_emails,
        actor_username=user["username"],
        request=request,
    )
    record_audit(
        user["username"],
        "permits.generate_renewals",
        "permits",
        "recurring",
        f"days={body.days_ahead}, created_bills={res['created_bills']}, emailed={res['emailed']}",
    )
    return {**res, "items": _visible_renewals(res["items"])}
