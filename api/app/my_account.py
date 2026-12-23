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

"""Unified 'My Account' summary & self-service profile endpoints."""

from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, Field

from .paging import Limit, Offset, cut_pages
from .audit import record_audit
from .auth.sessions import verify_recent_reauth_for_user, issue_email_verification_token, require_authenticated
from .auth.config import require_not_demo_mode
from .auth.session_queries import drop_verification_tokens
from .user_queries import drop_reset_tokens
from .blog_utils import validate_optional_email
from .civic_time import city_today
from .crypto import decrypt_secret
from .db import pool
from .money import format_cents, parse_fee_cents
from .stripe_api import get_external_payment_url
from .registry import is_feature_enabled, get_enabled_module_ids, get_enabled_modules
from .mail import get_app_base_url
from . import mail, rate_limit, tenancy
from .rows import Conn

router = APIRouter(prefix="/api/my-account", tags=["my-account"])


class ProfileUpdateIn(BaseModel):
    email: str | None = Field(None, max_length=254)
    first_name: str | None = Field(None, max_length=100)
    last_name: str | None = Field(None, max_length=100)


@router.put("/profile")
def update_my_profile(body: ProfileUpdateIn, request: Request, user: dict = Depends(require_authenticated)):
    require_not_demo_mode("Updating account profile")
    if body.email is None and body.first_name is None and body.last_name is None:
        raise HTTPException(status_code=400, detail="No profile fields to update")
    new_email: str | None = None
    if body.email is not None:
        try:
            new_email = validate_optional_email(body.email or "")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    new_first = body.first_name.strip() if body.first_name is not None else None
    new_last = body.last_name.strip() if body.last_name is not None else None

    email_changed = False
    verified_after = False
    final_email = ""
    final_first = ""
    final_last = ""
    try:
        with pool.connection() as conn, conn.transaction():
            # Locked until the update commits, so the comparison cannot go stale.
            cur_row = conn.execute("SELECT email FROM users WHERE id = %s FOR UPDATE", (user["id"],)).fetchone()
            cur_email = (cur_row[0] if cur_row else "") or ""
            final_email = cur_email if new_email is None else new_email
            email_changed = new_email is not None and new_email.lower() != cur_email.strip().lower()
            if email_changed:
                verify_recent_reauth_for_user(request, user, conn=conn)
            if new_email:
                dup = conn.execute(
                    "SELECT 1 FROM users WHERE LOWER(email) = LOWER(%s) AND id <> %s AND email <> ''",
                    (new_email, user["id"]),
                ).fetchone()
                if dup:
                    raise HTTPException(status_code=409, detail="Email address is already in use")
            upd = conn.execute(
                "UPDATE users SET "
                "email = COALESCE(%s, email), "
                "email_verified = CASE WHEN %s THEN FALSE ELSE email_verified END, "
                "first_name = COALESCE(%s, first_name), "
                "last_name = COALESCE(%s, last_name) "
                "WHERE id = %s RETURNING email, COALESCE(email_verified, FALSE) AS email_verified, "
                "COALESCE(first_name, '') AS first_name, COALESCE(last_name, '') AS last_name",
                (new_email, email_changed, new_first, new_last, user["id"]),
            ).fetchone()
            if upd:
                final_email = upd["email"] or ""
                verified_after = bool(upd["email_verified"])
                final_first = upd["first_name"] or ""
                final_last = upd["last_name"] or ""
            if email_changed:
                drop_verification_tokens(conn, user["id"])
                drop_reset_tokens(conn, user["id"])
    except UniqueViolation as exc:
        raise HTTPException(status_code=409, detail="Email address is already in use") from exc
    record_audit(user["username"], "user.profile_updated", "users", user["id"], "Updated account profile")
    return {
        "id": user["id"],
        "username": user["username"],
        "role": user["role"],
        "email": final_email,
        "email_verified": verified_after,
        "first_name": final_first,
        "last_name": final_last,
    }


@router.post("/verify-email/request")
def request_my_email_verification(request: Request, user: dict = Depends(require_authenticated)):
    require_not_demo_mode("Email verification")
    if user.get("is_platform_support"):
        raise HTTPException(status_code=400, detail="Platform support sessions do not have a local profile email")

    with pool.connection() as conn:
        urow = conn.execute(
            "SELECT email, COALESCE(email_verified, FALSE) AS email_verified FROM users WHERE id = %s AND is_active = TRUE",
            (user["id"],),
        ).fetchone()
    if not urow:
        raise HTTPException(status_code=404, detail="User account not found")
    cur_email = (urow["email"] or "").strip()
    if not cur_email:
        raise HTTPException(status_code=400, detail="Save an email address on your profile before requesting verification")
    if bool(urow["email_verified"]):
        return {"ok": True, "already_verified": True, "message": "Your email address is already verified."}

    base_url = get_app_base_url(request, require_configured=True)
    if not base_url:
        raise HTTPException(status_code=400, detail="APP_BASE_URL must be configured before sending verification emails")

    tenant_slug = (tenancy.get_current_tenant_slug() or "default").lower().strip()
    allowed_acct, _, retry_after = rate_limit.rate_limiter.check("email_verify_account", f"{tenant_slug}:{user['id']}", 3, 3600)
    if not allowed_acct:
        raise HTTPException(
            status_code=429,
            detail="Too many verification emails requested. Please try again later.",
            headers={"Retry-After": str(retry_after)},
        )

    with pool.connection() as conn, conn.transaction():
        email_msg = issue_email_verification_token(conn, user["id"], user["username"], cur_email, base_url)
        record_audit(
            user["username"],
            "user.email_verification_requested",
            "users",
            str(user["id"]),
            f"Requested email verification for {cur_email}",
            conn=conn,
        )
        mail.send_direct_email(*email_msg, conn=conn)
    return {"ok": True, "already_verified": False, "message": f"Verification link sent to {cur_email}."}


def _account_permits(conn: Conn, uid: int, page: tuple[int, int]) -> list[dict]:
    """The person's own permit applications."""
    p_rows = conn.execute(
        "SELECT id, permit_number, permit_type_name, permit_use_name, property_address, "
        "status, fee_amount, payment_status, created_at, updated_at "
        "FROM permits WHERE applicant_user_id = %s ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s",
        (uid, *page),
    ).fetchall()
    return [
        {
            "id": r["id"],
            "permit_number": r["permit_number"],
            "permit_type_name": r["permit_type_name"],
            "permit_use_name": r["permit_use_name"],
            "property_address": r["property_address"],
            "status": r["status"],
            "fee_amount": r["fee_amount"] or "",
            "payment_status": r["payment_status"] or "unpaid",
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
            "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
        }
        for r in p_rows
    ]


def _account_inspections(conn: Conn, uid: int, page: tuple[int, int]) -> list[dict]:
    """Inspections on the person's own permits."""
    i_rows = conn.execute(
        "SELECT i.id, i.permit_id, p.permit_number, p.property_address, i.inspection_type, "
        "i.scheduled_date, i.requested_window, i.result, i.inspector "
        "FROM permit_inspections i JOIN permits p ON p.id = i.permit_id "
        "WHERE p.applicant_user_id = %s "
        "ORDER BY (i.scheduled_date = ''), i.scheduled_date DESC, i.id DESC LIMIT %s OFFSET %s",
        (uid, *page),
    ).fetchall()
    return [
        {
            "id": r["id"],
            "permit_id": r["permit_id"],
            "permit_number": r["permit_number"],
            "property_address": r["property_address"] or "",
            "inspection_type": r["inspection_type"],
            "scheduled_date": r["scheduled_date"] or "",
            "scheduled_time": r["requested_window"] or "",
            "status": r["result"] or "scheduled",
            "inspector_name": r["inspector"] or "",
        }
        for r in i_rows
    ]


def _account_complaints(conn: Conn, uid: int, page: tuple[int, int]) -> list[dict]:
    """Complaints the person filed while signed in."""
    c_rows = conn.execute(
        "SELECT id, complaint_number, ordinance_section, subject_property_address, status, created_at, updated_at "
        "FROM complaints WHERE complainant_user_id = %s ORDER BY id DESC LIMIT %s OFFSET %s",
        (uid, *page),
    ).fetchall()
    return [
        {
            "id": r["id"],
            "complaint_number": r["complaint_number"],
            "category": r["ordinance_section"] or "",
            "property_address": r["subject_property_address"] or "",
            "status": r["status"],
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
            "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
        }
        for r in c_rows
    ]


def _account_reservations(conn: Conn, email: str, page: tuple[int, int]) -> list[dict]:
    """Facility reservations requested with this address."""
    r_rows = conn.execute(
        "SELECT id, reservation_number, facility_name, event_date, rental_mode, "
        "start_time, end_time, event_title, fee_amount, payment_status, status, created_at "
        "FROM facility_reservations WHERE LOWER(requester_email) = LOWER(%s) "
        "ORDER BY event_date DESC, id DESC LIMIT %s OFFSET %s",
        (email, *page),
    ).fetchall()
    return [
        {
            "id": r["id"],
            "reservation_number": r["reservation_number"],
            "facility_name": r["facility_name"],
            "event_date": r["event_date"].isoformat() if hasattr(r["event_date"], "isoformat") else str(r["event_date"]),
            "rental_mode": r["rental_mode"] or "full_day",
            "start_time": r["start_time"] or "",
            "end_time": r["end_time"] or "",
            "event_title": r["event_title"] or "",
            "fee_amount": r["fee_amount"] or "",
            "payment_status": r["payment_status"] or "unpaid",
            "status": r["status"],
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        }
        for r in r_rows
    ]


def _account_records_requests(conn: Conn, email: str, page: tuple[int, int]) -> list[dict]:
    """Records requests made with this address."""
    rr_rows = conn.execute(
        "SELECT id, request_number, subject, department, status, due_date, "
        "fee_estimate, fulfillment_filename, created_at, updated_at "
        "FROM public_records_requests WHERE LOWER(requester_email) = LOWER(%s) "
        "ORDER BY id DESC LIMIT %s OFFSET %s",
        (email, *page),
    ).fetchall()
    return [
        {
            "id": r["id"],
            "request_number": r["request_number"],
            "subject": r["subject"],
            "department": r["department"],
            "status": r["status"],
            "due_date": r["due_date"] or "",
            "fee_estimate": r["fee_estimate"] or "",
            "fulfillment_filename": r["fulfillment_filename"] or "",
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
            "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
        }
        for r in rr_rows
    ]


def _account_form_submissions(conn: Conn, email: str, page: tuple[int, int]) -> list[dict]:
    """Forms submitted with this address."""
    f_rows = conn.execute(
        "SELECT s.id, s.form_id, f.title, f.form_kind, s.status, s.created_at "
        "FROM city_form_submissions s JOIN city_forms f ON f.id = s.form_id "
        "WHERE LOWER(s.submitter_email) = LOWER(%s) ORDER BY s.id DESC LIMIT %s OFFSET %s",
        (email, *page),
    ).fetchall()
    return [
        {
            "id": r["id"],
            "form_id": r["form_id"],
            "form_title": r["title"],
            "form_kind": r["form_kind"],
            "status": r["status"],
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        }
        for r in f_rows
    ]


def _account_subscriptions(conn: Conn, email: str, page: tuple[int, int]) -> list[dict]:
    """Active email subscriptions."""
    sub_rows = conn.execute(
        "SELECT topic, created_at FROM public_subscriptions "
        "WHERE LOWER(email) = LOWER(%s) AND is_active = TRUE ORDER BY topic, id LIMIT %s OFFSET %s",
        (email, *page),
    ).fetchall()
    return [
        {"topic": r["topic"], "created_at": r["created_at"].isoformat() if r["created_at"] else None}
        for r in sub_rows
    ]


def _account_bills(conn: Conn, email: str, enabled: set[str], page: tuple[int, int]) -> list[dict]:
    """Bills for this address, from the modules that are on."""
    allowed_bill_types = [
        bt
        for bt, mod in (("utility", "utilities"), ("citation", "citations"), ("license", "licensing"))
        if mod in enabled
    ] + ["misc"]
    b_rows = conn.execute(
        "SELECT id, reference_number, bill_type, account_number, service_address, "
        "description, amount_due_cents, due_date, payment_status, created_at, amount_paid_cents "
        "FROM municipal_bills WHERE LOWER(payer_email) = LOWER(%s) AND bill_type = ANY(%s) "
        "ORDER BY (payment_status IN ('unpaid', 'partial')) DESC, id DESC LIMIT %s OFFSET %s",
        (email, allowed_bill_types, *page),
    ).fetchall()
    return [
        {
            "id": r["id"],
            "reference_number": r["reference_number"],
            "bill_type": r["bill_type"],
            "account_number": r["account_number"] or "",
            "service_address": r["service_address"] or "",
            "description": r["description"] or "",
            "amount_due": format_cents(r["amount_due_cents"]),
            "due_date": r["due_date"] or "",
            "payment_status": r["payment_status"] or "unpaid",
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
            "amount_paid": format_cents(r["amount_paid_cents"]),
            "balance_due": _balance_due(r["amount_due_cents"], r["amount_paid_cents"]) if r["payment_status"] in ("unpaid", "partial") else "",
        }
        for r in b_rows
    ]


def _account_lists(
    conn: Conn, uid: int, email: str, enabled: set[str], page: tuple[int, int],
) -> dict[str, list[dict]]:
    """Every list on the page. Those matched by address stay empty until the address is verified."""
    names = (
        "permits", "inspections", "complaints", "reservations",
        "records_requests", "form_submissions", "subscriptions", "bills",
    )
    lists: dict[str, list[dict]] = {name: [] for name in names}
    if "permits" in enabled:
        lists["permits"] = _account_permits(conn, uid, page)
        lists["inspections"] = _account_inspections(conn, uid, page)
    if "complaints" in enabled:
        lists["complaints"] = _account_complaints(conn, uid, page)
    if not email:
        return lists
    if is_feature_enabled("reservations", "reservations"):
        lists["reservations"] = _account_reservations(conn, email, page)
    if "records" in enabled and is_feature_enabled("records", "foia_requests"):
        lists["records_requests"] = _account_records_requests(conn, email, page)
    if "communications" in enabled:
        lists["form_submissions"] = _account_form_submissions(conn, email, page)
    lists["subscriptions"] = _account_subscriptions(conn, email, page)
    lists["bills"] = _account_bills(conn, email, enabled, page)
    return lists


def _account_counts(lists: dict[str, list[dict]]) -> dict[str, int]:
    """The totals shown above the lists."""
    permits, inspections, complaints = lists["permits"], lists["inspections"], lists["complaints"]
    reservations, bills = lists["reservations"], lists["bills"]
    today_str = city_today().isoformat()
    open_permits = sum(1 for p in permits if p["status"] not in ("closed", "denied", "withdrawn", "expired"))
    unpaid_permits = [
        p for p in permits
        if p["payment_status"] == "unpaid"
        and p["status"] not in ("denied", "withdrawn", "expired", "cancelled", "revoked", "closed")
        and parse_fee_cents(p["fee_amount"]) > 0
    ]
    unpaid_reservations = [
        r for r in reservations
        if r["payment_status"] == "unpaid"
        and r["status"] in ("approved", "confirmed")
        and parse_fee_cents(r["fee_amount"]) > 0
    ]
    unpaid_bills = [b for b in bills if parse_fee_cents(b["balance_due"]) > 0]
    open_complaints = sum(1 for c in complaints if c["status"] not in ("closed", "resolved", "dismissed"))
    upcoming_inspections = sum(
        1 for i in inspections
        if i["status"] in ("scheduled", "pending") and (not i["scheduled_date"] or i["scheduled_date"] >= today_str)
    )
    return {
        "open_permits": open_permits,
        "total_permits": len(permits),
        "unpaid_items": len(unpaid_permits) + len(unpaid_reservations) + len(unpaid_bills),
        "upcoming_inspections": upcoming_inspections,
        "open_complaints": open_complaints,
        "total_complaints": len(complaints),
        "reservations": len(reservations),
        "records_requests": len(lists["records_requests"]),
        "form_submissions": len(lists["form_submissions"]),
        "subscriptions": len(lists["subscriptions"]),
        "bills": len(bills),
    }


@router.get("/summary")
def get_my_account_summary(
    response: Response, limit: Limit = 50, offset: Offset = 0, user: dict = Depends(require_authenticated),
):
    enabled = set(get_enabled_module_ids())
    uid = user["id"]
    can_match_email = bool(user.get("email_verified"))
    raw_user_email = (user.get("email") or "").strip()
    email = raw_user_email if can_match_email else ""

    with pool.connection() as conn:
        stripe_row = conn.execute(
            "SELECT enabled, api_key FROM core_integrations WHERE provider = 'stripe'"
        ).fetchone()
        stripe_enabled = bool(stripe_row and stripe_row["enabled"] and decrypt_secret(stripe_row["api_key"] or "").strip())
        external_payment_url = get_external_payment_url(conn)
        lists = _account_lists(conn, uid, email, enabled, (limit + 1, offset))
        # The totals are of the newest rows, whichever page was asked for.
        newest = _account_lists(conn, uid, email, enabled, (limit, 0)) if offset else None
        module_lists = [
            {"id": m.id, "label": m.name, "items": [asdict(item) for item in m.account_items(conn, user)[:limit]]}
            for m in get_enabled_modules() if m.account_items
        ]
    lists = cut_pages(response, lists, limit, offset)

    return {
        "user": {
            "id": user["id"],
            "username": user["username"],
            "role": user["role"],
            "email": raw_user_email,
            "email_verified": can_match_email,
            "first_name": user.get("first_name") or "",
            "last_name": user.get("last_name") or "",
        },
        "enabled_modules": sorted(enabled),
        "stripe_enabled": stripe_enabled,
        "external_payment_url": external_payment_url,
        "counts": _account_counts(newest or lists),
        "module_lists": module_lists,
        **lists,
    }


def _balance_due(due_cents: int | None, paid_cents: int | None) -> str:
    return format_cents(max(0, (due_cents or 0) - (paid_cents or 0)))
