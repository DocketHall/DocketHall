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
from collections.abc import Callable
import json
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from datetime import timedelta

from ....text.stand_ins import SYSTEM
from ....values.civic_time import city_today
from ....saving.ask_first import ask_first
from ....audit import record_audit
from ....auth.roles import has_permission
from ....auth.config import require_not_demo_mode, is_demo_mode
from ....auth.sessions import require_permission
from ....db import pool
from ....payments.bill_queries import insert_bill_if_new
from ....messages.mail import send_direct_email, send_notification_email
from ....registry import is_feature_enabled, is_module_enabled, permit_types_sold_by_modules, permits_sold_by_modules
from ..activity import log_activity
from ..applications.queries import give_number, number_until_saved
from ..status.sold_permits import refuse_if_sold_by_module
from ..related_records import revoked_renewals
from ..notices import (
    applicant_notice_allowed,
    build_payment_context,
    card_payments_on,
    emailed_instructions,
    received_text,
)
from ..parcels.property_links import link_permits_to_parcels
from ..applications.whose_permit import resolve_applicant_email
from ..licensing_staff import require_licensing_staff
from ..access import check_permit_access
from ..catalog.reading import load_settings
from ..loading import get_permit_or_404
from ..applications import applying as applications
from ..applications.queries import active_type, active_use
from ..applications.applying import validate_submission_fields
from .bills import bill_for_renewal, contractor_bill_start, license_bill_reference, program_bill_start
from ..schema import FAILED_RENEWAL_STATUSES, FINISHED_PERMIT_STATUSES, RENEWABLE_PERMIT_STATUSES
from ..fees.value_fees import catalog_price
from ..review.reviewers import send_review_request_email
from ....values.bounded_types import TypedCents
from ....values.money import format_cents, read_cents
from ....db.rows import Conn, Row, returned_row
from ....values.dates import in_words
from ..links import own_permit_link, staff_permit_link
from ....text.words import counted
from ..staff_answers import PermitDetailOut, RenewalsGeneratedOut, UpcomingRenewalsOut

permit_router = APIRouter()
router = APIRouter()


# A renewal that never took effect leaves the permit due. A closed or expired renewal did take effect.
# A revoked one is left out on purpose: a revocation is final, so the holder gets no reminder and no new bill
# for the permit it renewed, and only staff can start another renewal of it.


@permit_router.post(
    "/{permit_id}/renew", status_code=201, response_model=PermitDetailOut, response_model_exclude_unset=True,
)
def renew_permit(
    permit_id: int,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    """Clone an existing permit or annual license into a fresh renewal application."""

    with pool.connection() as conn, conn.transaction():
        src = get_permit_or_404(conn, permit_id)
        check_permit_access(src, user)
        if (src.get("status") or "").strip().lower() not in RENEWABLE_PERMIT_STATUSES:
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
        t_row = active_type(conn, src["permit_type_id"])
        if not t_row:
            raise HTTPException(status_code=400, detail="Selected permit type is no longer active")
        u_row = active_use(conn, src["permit_use_id"], src["permit_type_id"])
        if not u_row:
            raise HTTPException(status_code=400, detail="Selected permit use is no longer active")

        custom_data = validate_submission_fields(t_row, src)
        billed_on = bill_for_renewal(conn, permit_id, src["expires_at"])
        fee_cents = catalog_price(conn, t_row, u_row, src["estimated_value_cents"]).total_cents
        listed_fee = f"Its listed fee is {format_cents(fee_cents)}." if fee_cents is not None else ""
        ask_first(
            "permits.renew", f"Renew permit {src['permit_number']}?",
            because=[
                f"A new application for {t_row['name']} — {u_row['name']} is sent to the city with the details of this permit.",
                f"Its fee is on bill {billed_on}, so nothing more is charged for it." if billed_on else listed_fee,
            ],
            button="Renew",
        )

        row = returned_row(conn.execute(
            "INSERT INTO permits "
            "(permit_number, applicant_user_id, applicant_username, "
            " permit_type_id, permit_use_id, permit_type_name, permit_use_name, "
            " applicant_name, applicant_email, applicant_phone, "
            " property_address, building_name, suite_name, parcel_id, owner_name, "
            " contractor_id, contractor_name, contractor_license, project_description, estimated_value_cents, "
            " accepted_terms, status, fee_amount_cents, permit_kind, project_name, custom_data, renewed_from_id) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'submitted', %s, %s, %s, %s::jsonb, %s) "
            "RETURNING id",
            (
                number_until_saved(),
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
                src["estimated_value_cents"],
                bool(src.get("accepted_terms")),
                u_row["fee_amount_cents"],
                t_row["kind"] or "construction",
                src.get("project_name") or "",
                json.dumps(custom_data),
                permit_id,
            ),
        ))
        new_id = row["id"]
        final_num = give_number(conn, new_id)
        link_permits_to_parcels(conn, new_id)
        conn.execute(
            "UPDATE permits n SET parcel_verified_by = s.parcel_verified_by, "
            "applicant_email_set_by = s.applicant_email_set_by FROM permits s WHERE n.id = %s AND s.id = %s",
            (new_id, permit_id),
        )
        initial_reviewer_emails = applications.finalize_permit_submission(
            conn,
            new_id,
            t_row,
            u_row,
            user,
            value_cents=src["estimated_value_cents"],
            billed_on=billed_on,
            contractor_id=src.get("contractor_id"),
            contractor_license=src.get("contractor_license") or "",
        )
        log_activity(
            conn, new_id, "Renewal Submitted", user["username"],
            f"Renewed from {src['permit_number']}" + (f". The fee is on bill {billed_on}." if billed_on else ""),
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
                conn=conn,
            )
        send_notification_email(
            "permits_submitted",
            f"Renewal Application {final_num} (from {src['permit_number']})",
            f"Renewal {final_num} ({t_row['name']} — {u_row['name']}) was submitted by {user['username']}.",
            link_path=f"/app{staff_permit_link(new_id)}",
            conn=conn,
            actor=user["username"],
            not_to=tuple(address for address, _ in initial_reviewer_emails),
        )
        if applicant_email and applicant_notice_allowed(applicant_email):
            email_body = (
                f"Your renewal application {final_num} ({t_row['name']} — {u_row['name']}) "
                f"from {src['permit_number']} has been received and is waiting for review."
                + (f" The renewal fee is on bill {billed_on}, so nothing more is charged for it here." if billed_on else "")
                + received_text(result, pay_ctx)
            )
            send_direct_email(
                [applicant_email],
                f"Renewal Application Received: {final_num}",
                email_body,
                link_path=f"/app{own_permit_link(new_id)}",
                conn=conn,
            )
    return result


class RenewalsGenerateIn(BaseModel):
    """The default fees are for items that no catalog or record prices."""

    days_ahead: int = Field(default=60, ge=1, le=365)
    default_license_fee: TypedCents = 10000
    default_compliance_fee: TypedCents = 7500
    default_contractor_fee: TypedCents = 10000
    send_emails: bool = True


# Items that lapsed longer ago than this are treated as abandoned and are not billed.
_RENEWAL_LOOKBACK_DAYS = 90


def _license_price(conn: Conn, license_row: Row) -> int | None:
    """What renewing this license costs today. None when the catalog names no amount or no longer lists it."""
    t_row = active_type(conn, license_row["permit_type_id"])
    u_row = active_use(conn, license_row["permit_use_id"], license_row["permit_type_id"])
    return catalog_price(conn, t_row, u_row, license_row["estimated_value_cents"]).total_cents if t_row and u_row else None


def _collect_upcoming_renewals(conn: Conn, days_ahead: int = 60) -> list[dict]:
    today = city_today(conn)
    cutoff = today + timedelta(days=max(1, min(days_ahead, 365)))
    earliest = today - timedelta(days=_RENEWAL_LOOKBACK_DAYS)
    items: list[dict] = []

    # 1. Expiring annual licenses. Construction permits expire too, but they are not renewed yearly.
    # Nor are those that came with a purchase: the holder buys again when sales reopen.
    p_rows = conn.execute(
        "SELECT id, permit_number, permit_type_name, permit_kind, applicant_name, applicant_email, "
        "       property_address, permit_type_id, permit_use_id, estimated_value_cents, expires_at "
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
        items.append({
            "category": "business_license",
            "category_label": "Annual License",
            "source_id": r["id"],
            "reference": r["permit_number"],
            "bill_reference": license_bill_reference(r["id"], exp_d.isoformat()),
            "bill_type": "license",
            "entity_name": r["applicant_name"] or r["permit_type_name"] or "License Holder",
            "email": resolve_applicant_email(conn, {"id": r["id"], "applicant_email": r["applicant_email"]}),
            "address": r["property_address"] or "",
            "description": f"Annual Renewal: {r['permit_type_name'] or r['permit_number']}",
            "fee_cents": _license_price(conn, r),
            "expires_at": exp_d.isoformat(),
            "days_remaining": (exp_d - today).days,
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
            "bill_reference": f"{program_bill_start(r['id'])}{yr}",
            "bill_type": "misc",
            "entity_name": r["local_agent_name"] or r["owner_name"] or "Property Owner",
            "email": (r["local_agent_email"] or "").strip(),
            "address": r["property_address"] or "",
            "description": f"{r['program_type']} Inspection Renewal — {r['property_address']}",
            "fee_cents": None,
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
            "bill_reference": f"{contractor_bill_start(r['id'])}{yr}",
            "bill_type": "license",
            "entity_name": r["business_name"] or r["contact_name"] or "Contractor",
            "email": (r["email"] or "").strip(),
            "address": r["address"] or "",
            "description": f"Contractor Registration Renewal ({r['license_number']} — {r['business_name']})",
            "fee_cents": None,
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
        if it["category"] not in features or is_feature_enabled("permits", features[it["category"]])
    ]


def _nobody_to_ask(_bills: list[dict], _emailed: int) -> None:
    """The nightly job goes ahead."""


def _ask_before_billing(bills: list[dict], emailed: int) -> None:
    if not bills:
        return
    total = sum(read_cents(bill["bill_amount"]) or 0 for bill in bills)
    ask_first(
        "permits.renewal_bills", f"Create {counted(len(bills), 'renewal bill')} for {format_cents(total)} in all?",
        because=f"People emailed a notice of their bill: {emailed}." if emailed else "Nobody is emailed.",
        button="Create Bills",
    )


def run_recurring_renewals(
    days_ahead: int = 60,
    *,
    default_license_fee: int = 10000,
    default_compliance_fee: int = 7500,
    default_contractor_fee: int = 10000,
    send_emails: bool = True,
    actor_username: str = SYSTEM,
    agree: Callable[[list[dict], int], None] = _nobody_to_ask,
) -> dict:
    """Bill every license, program and registration that runs out soon, and email its holder.

    `agree` sees the new bills and how many people are emailed, and may still raise: then none of it is kept.
    """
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
        # Somebody renewing a license holds this lock, so the list below sees either their renewal or none.
        # harmless: without a condition it locks more permits than it has to
        conn.execute("SELECT id FROM permits WHERE permit_kind = 'annual_license' AND expires_at IS NOT NULL ORDER BY id FOR UPDATE")
        items = _collect_upcoming_renewals(conn, days_ahead=days_ahead)
        # A renewal is paid as a bill, by card when the city takes cards.
        # harmless: the note is only used when an email is sent about an item
        pay_note = (
            emailed_instructions(conn, load_settings(conn), card_payments=card_payments_on(conn))
            if send_emails and items else ""
        )
        has_bills = conn.execute("SELECT to_regclass('municipal_bills')").fetchone()
        bills_ok = bool(has_bills and has_bills[0])
        new_bills: list[dict] = []
        skipped_existing = 0
        emailed = 0
        fee_defaults = {
            "business_license": default_license_fee,
            "compliance_program": default_compliance_fee,
            "contractor": default_contractor_fee,
        }
        for it in items:
            cents = fee_defaults[it["category"]] if it["fee_cents"] is None else it["fee_cents"]
            amt = format_cents(cents)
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
                    "amount_due_cents": cents,
                    "due_date": it["expires_at"],
                    "created_by": actor_username,
                })
                if not inserted:
                    skipped_existing += 1
                    continue
                it["bill_exists"] = True
                it["payment_status"] = "unpaid" if cents else "paid"
                it["bill_amount"] = amt
                new_bills.append(it)

            if send_emails and bills_ok and it["email"]:
                pending_emails.append((
                    it["email"],
                    f"Renewal Notice and Bill — {it['reference']}",
                    f"Hello {it['entity_name']},\n\n"
                    f"Your {it['category_label']} ({it['reference']}) is due for renewal on {in_words(it['expires_at'])}.\n"
                    f"- Description: {it['description']}\n"
                    f"- Renewal Fee: {amt}\n"
                    f"- Payment Reference #: {it['bill_reference']}\n\n"
                    + ("Nothing is due for this renewal." if not cents else
                    f"To pay, sign in to My Account with this email address ({it['email']}) and open this bill, "
                    "or contact City Hall and quote the Payment Reference #."
                    + (f"\n\n{pay_note}" if pay_note else "")),
                ))
        for recipient, subject, body_txt in pending_emails:
            if send_direct_email([recipient], subject, body_txt, link_path="/app/my-account", conn=conn):
                emailed += 1
        agree(new_bills, emailed)
        if new_bills or emailed:
            record_audit(
                actor_username, "permits.generate_renewals", "permits", "recurring",
                f"days={days_ahead}, created_bills={len(new_bills)}, emailed={emailed}", conn=conn,
            )

    return {
        "days_ahead": days_ahead,
        "total_upcoming": len(items),
        "created_bills": len(new_bills),
        "skipped_existing": skipped_existing,
        "emailed": emailed,
        "items": items,
    }


@router.get("/renewals/upcoming", response_model=UpcomingRenewalsOut, response_model_exclude_unset=True)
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


@router.post("/renewals/generate", response_model=RenewalsGeneratedOut, response_model_exclude_unset=True)
def generate_recurring_renewals(
    body: RenewalsGenerateIn,
    user: dict = Depends(require_licensing_staff),
):
    require_not_demo_mode("Generating recurring renewals")
    # audit-exempt: run_recurring_renewals calls record_audit()
    res = run_recurring_renewals(
        days_ahead=body.days_ahead,
        default_license_fee=body.default_license_fee,
        default_compliance_fee=body.default_compliance_fee,
        default_contractor_fee=body.default_contractor_fee,
        send_emails=body.send_emails,
        actor_username=user["username"],
        agree=_ask_before_billing,
    )
    return {**res, "items": _visible_renewals(res["items"])}
