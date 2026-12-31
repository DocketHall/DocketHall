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

import re
from collections import Counter
from collections.abc import Callable
from dataclasses import asdict
from functools import partial
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, Field, field_validator

from ..values.bounded_types import Email, Phone, RequiredText
from ..answers.paging import Limit, Offset, cut_pages
from ..audit import record_audit
from ..auth.sessions import verify_recent_reauth_for_user, issue_email_verification_token, require_session_authenticated
from ..auth.config import require_not_demo_mode
from ..auth.session_queries import drop_verification_tokens, verification_waiting
from ..auth.usernames import address_taken
from ..sign_in import account_writes
from ..auth.user_queries import drop_reset_tokens
from ..credentials.crypto import decrypt_secret
from ..db import pool
from ..registry.module_answers import answer_of
from ..registry.module_parts import AccountItem, AccountPage
from ..payments.my_bills import bills_for_email
from ..db.rows import require_row, returned_row
from ..payments.stripe_api import get_external_payment_url, key_rejected
from ..registry import get_all_registered_modules, get_enabled_module_ids, get_enabled_modules, modules_shown
from ..messages.mail import email_base_url
from ..storage import remove_storage_objects
from .. import tenancy
from ..limits import rate_limit
from ..messages import mail
from ..people import residency, saved_contact
from ..people.saved_contact import SavedAddressesOut
from ..answers import LEFT_OUT, Answer
from ..people.saved_contact import SavedAddressOut
from ..payments.values import BillType, PaymentStatus
from .users import VerificationSentOut
from ..text.words import ListedStatusKind

router = APIRouter(prefix="/api/my-account", tags=["my-account"])


class MyAccountProfileOut(Answer):
    id: int
    username: str
    role: str
    email: str
    email_verified: bool
    first_name: str
    last_name: str
    phone: str


class AddressCheckOut(Answer):
    enabled: bool
    connections: list[str]
    must_live_there: bool


class MyAccountItemOut(Answer):
    title: str
    detail: str
    status: str
    href: str
    status_kind: ListedStatusKind


class ModuleListPageOut(Answer):
    id: str
    label: str
    items: list[MyAccountItemOut]


class MyAccountBillOut(Answer):
    id: int
    reference_number: str
    bill_type: BillType
    account_number: str
    service_address: str
    description: str
    amount_due: str
    due_date: str
    payment_status: PaymentStatus
    created_at: str
    amount_paid: str
    balance_due: str


class MyAccountComplaintOut(Answer):
    id: int
    complaint_number: str
    category: str
    property_address: str
    status: str
    created_at: str | None
    updated_at: str


class MyAccountInspectionOut(Answer):
    id: int
    permit_id: int
    permit_number: str
    property_address: str
    inspection_type: str
    scheduled_date: str
    scheduled_time: str
    status: str
    inspector_name: str


class MyAccountFeeSummaryOut(Answer):
    fees_assessed_cents: int
    balance_due_cents: int


class MyAccountPermitOut(Answer):
    id: int
    permit_number: str
    permit_type_name: str
    permit_use_name: str
    property_address: str
    status: str
    fee_amount: str
    payment_status: str
    fee_summary: MyAccountFeeSummaryOut
    created_at: str
    updated_at: str


class MyAccountRecordsRequestOut(Answer):
    id: int
    request_number: str
    subject: str
    department: str
    status: str
    due_date: str
    fee_estimate: str
    fulfillment_filename: str
    created_at: str | None
    updated_at: str | None


class MyAccountReservationOut(Answer):
    id: int
    reservation_number: str
    facility_name: str
    event_date: str
    rental_mode: str
    start_time: str
    end_time: str
    event_title: str
    fee_amount: str
    payment_status: str
    status: str
    created_at: str | None


class MyAccountSpotOrderOut(Answer):
    id: int
    order_number: str
    name: str
    spots: str
    starts_at: str
    ends_at: str
    total_cents: int
    status: str
    hold_expires_at: str | None
    detail: str
    href: str


class MyAccountSubmissionOut(Answer):
    id: int
    form_id: int
    form_title: str
    form_kind: str
    status: str
    created_at: str | None


class MyAccountSubscriptionOut(Answer):
    topic: str
    label: str
    created_at: str


class MyAccountUserOut(Answer):
    id: int
    username: str
    role: str
    email: str
    email_verified: bool
    verification_sent: bool
    first_name: str
    last_name: str
    phone: str
    addresses: list[SavedAddressOut]


class AccountSummaryOut(Answer):
    """Each module adds its own lists (``Account`` in ``module_parts.py``). These are the ones that are built in."""

    may_have_more = True

    user: MyAccountUserOut
    address_checks: AddressCheckOut
    enabled_modules: list[str]
    stripe_enabled: bool
    external_payment_url: str
    counts: dict[str, int]
    unavailable: list[str]
    module_lists: list[ModuleListPageOut]
    permits: list[MyAccountPermitOut]
    inspections: list[MyAccountInspectionOut]
    records_requests: list[MyAccountRecordsRequestOut]
    complaints: list[MyAccountComplaintOut]
    reservations: list[MyAccountReservationOut]
    spot_orders: list[MyAccountSpotOrderOut] = LEFT_OUT
    form_submissions: list[MyAccountSubmissionOut]
    subscriptions: list[MyAccountSubscriptionOut]
    bills: list[MyAccountBillOut]


class ProfileUpdateIn(BaseModel):
    email: Email | None = None
    first_name: RequiredText | None = Field(None, max_length=100)
    last_name: str | None = Field(None, max_length=100)
    phone: Phone | None = None



class AddressIn(BaseModel):
    label: RequiredText = Field(..., max_length=60)
    # Together they fit the 300 characters that forms take for an address.
    line1: RequiredText = Field(..., max_length=100)
    line2: str = Field("", max_length=60)
    city: RequiredText = Field(..., max_length=60)
    state: RequiredText = Field(..., max_length=2)
    zip_code: RequiredText = Field(..., max_length=10)
    connection: Literal["owner", "renter", "manager", "business", "other"]
    is_mailing: bool = False

    @field_validator("line2")
    @classmethod
    def _trimmed(cls, value: str) -> str:
        return value.strip()

    @field_validator("state")
    @classmethod
    def _is_a_state(cls, value: str) -> str:
        if value.upper() not in saved_contact.STATES:
            raise ValueError("Choose a state")
        return value.upper()

    @field_validator("zip_code")
    @classmethod
    def _is_a_zip_code(cls, value: str) -> str:
        if not re.fullmatch(r"[0-9]{5}(-[0-9]{4})?", value):
            raise ValueError("Enter a ZIP code, such as 55000 or 55000-1234")
        return value


def _own_account(user: dict) -> int:
    if user.get("is_platform_support"):
        raise HTTPException(status_code=400, detail="Platform support sessions do not have a local profile")
    return user["id"]


@router.put("/profile", response_model=MyAccountProfileOut, response_model_exclude_unset=True)
def update_my_profile(body: ProfileUpdateIn, request: Request, user: dict = Depends(require_session_authenticated)):
    require_not_demo_mode("Updating account profile")
    if not body.model_dump(exclude_none=True):
        raise HTTPException(status_code=400, detail="No profile fields to update")
    user_id = _own_account(user)
    new_email = body.email
    new_first = body.first_name
    new_last = body.last_name.strip() if body.last_name is not None else None

    try:
        with pool.connection() as conn, conn.transaction():
            # Locked until the update commits, so the comparison cannot go stale.
            saved = require_row(conn.execute(
                "SELECT username, email, email_verified FROM users WHERE id = %s FOR UPDATE", (user_id,)
            ).fetchone())
            cur_email = saved["email"] or ""
            email_changed = new_email is not None and new_email.lower() != cur_email.strip().lower()
            if email_changed:
                verify_recent_reauth_for_user(request, user, conn=conn)
            if new_email and address_taken(conn, new_email, by_other_than=user_id):
                raise HTTPException(status_code=409, detail="Email address is already in use")
            updated = returned_row(conn.execute(
                "UPDATE users SET "
                "email = COALESCE(%s, email), "
                "email_verified = CASE WHEN %s THEN FALSE ELSE email_verified END, "
                "first_name = COALESCE(%s, first_name), "
                "last_name = COALESCE(%s, last_name), "
                "phone = COALESCE(%s, phone) "
                "WHERE id = %s RETURNING email, email_verified, first_name, last_name, phone",
                (new_email, email_changed, new_first, new_last, body.phone, user_id),
            ))
            if email_changed:
                drop_verification_tokens(conn, user_id)
                drop_reset_tokens(conn, user_id)
                account_writes.tell_email_changed(conn, saved, updated["email"])
            record_audit(user["username"], "user.profile_updated", "users", user_id, "Updated account profile", conn=conn)
    except UniqueViolation as exc:
        raise HTTPException(status_code=409, detail="Email address is already in use") from exc
    return {
        "id": user["id"],
        "username": user["username"],
        "role": user["role"],
        "email": updated["email"],
        "email_verified": updated["email_verified"],
        "first_name": updated["first_name"],
        "last_name": updated["last_name"],
        "phone": updated["phone"],
    }


def _not_in_a_demo() -> None:
    """Asked before the address is checked, so that a demo gives the real reason."""
    require_not_demo_mode("Changing saved addresses")


@router.post(
    "/addresses", status_code=201, dependencies=[Depends(_not_in_a_demo)],
    response_model=SavedAddressesOut, response_model_exclude_unset=True,
)
def add_my_address(body: AddressIn, user: dict = Depends(require_session_authenticated)):
    """Each change answers with every address of the account, as making one the mailing address changes another."""
    user_id = _own_account(user)
    with pool.connection() as conn, conn.transaction():
        saved_contact.lock_account(conn, user_id)
        if saved_contact.count_addresses(conn, user_id) >= saved_contact.MAX_ADDRESSES:
            raise HTTPException(
                status_code=409,
                detail=f"You can save up to {saved_contact.MAX_ADDRESSES} addresses. Delete one to add another.",
            )
        saved_contact.add_address(conn, user_id, body.model_dump())
        # Staff read the audit log, so it does not say which address.
        record_audit(user["username"], "user.address_added", "users", user_id, "Added a saved address", conn=conn)
        return {"addresses": saved_contact.addresses_of(conn, user_id)}


@router.put(
    "/addresses/{address_id}", dependencies=[Depends(_not_in_a_demo)],
    response_model=SavedAddressesOut, response_model_exclude_unset=True,
)
def change_my_address(address_id: int, body: AddressIn, user: dict = Depends(require_session_authenticated)):
    user_id = _own_account(user)
    with pool.connection() as conn, conn.transaction():
        saved_contact.lock_account(conn, user_id)
        files = saved_contact.change_address(conn, user_id, address_id, body.model_dump())
        if files is None:
            raise HTTPException(status_code=404, detail="Address not found")
        record_audit(user["username"], "user.address_changed", "users", user_id, "Changed a saved address", conn=conn)
        addresses = saved_contact.addresses_of(conn, user_id)
    remove_storage_objects(files)
    return {"addresses": addresses}


@router.delete(
    "/addresses/{address_id}", dependencies=[Depends(_not_in_a_demo)],
    response_model=SavedAddressesOut, response_model_exclude_unset=True,
)
def delete_my_address(address_id: int, user: dict = Depends(require_session_authenticated)):
    user_id = _own_account(user)
    with pool.connection() as conn, conn.transaction():
        saved_contact.lock_account(conn, user_id)
        files = saved_contact.delete_address(conn, user_id, address_id)
        if files is None:
            raise HTTPException(status_code=404, detail="Address not found")
        record_audit(user["username"], "user.address_deleted", "users", user_id, "Deleted a saved address", conn=conn)
        addresses = saved_contact.addresses_of(conn, user_id)
    remove_storage_objects(files)
    return {"addresses": addresses}


@router.post("/verify-email/request", response_model=VerificationSentOut, response_model_exclude_unset=True)
def request_my_email_verification(user: dict = Depends(require_session_authenticated)):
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

    base_url = email_base_url()
    if not base_url:
        raise HTTPException(status_code=400, detail="APP_BASE_URL must be configured before sending verification emails")

    tenant_slug = tenancy.get_current_tenant_slug()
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


def _account_subscriptions(page: AccountPage) -> list[dict]:
    """Active email subscriptions."""
    sub_rows = page.conn.execute(
        "SELECT topic, created_at FROM public_subscriptions "
        "WHERE LOWER(email) = LOWER(%s) AND is_active = TRUE ORDER BY topic, id LIMIT %s OFFSET %s",
        (page.email, page.limit, page.offset),
    ).fetchall()
    # A topic of a module that is gone has no label.
    labels = {topic.id: topic.label for m in get_all_registered_modules() for topic in m.alerts.topics}
    return [
        {"topic": r["topic"], "label": labels.get(r["topic"], ""), "created_at": r["created_at"].isoformat() if r["created_at"] else None}
        for r in sub_rows
    ]


def _account_lists(page: AccountPage, failed: list[str]) -> dict[str, list[dict]]:
    """Every list on the page. Those matched by address stay empty until the address is verified."""
    enabled = set(get_enabled_module_ids())
    lists = {
        part.name: answer_of(page.conn, module.id, part.name, partial(part.read, page), [], failed) if module.id in enabled else []
        for module in modules_shown() for part in module.account.lists
    }
    lists["subscriptions"] = _account_subscriptions(page) if page.email else []
    lists["bills"] = bills_for_email(page, enabled) if page.email else []
    return lists


def _account_counts(lists: dict[str, list[dict]], failed: list[str]) -> dict[str, int]:
    """The totals shown above the lists."""
    counts = Counter({
        "subscriptions": len(lists["subscriptions"]),
        "bills": len(lists["bills"]),
    })
    for module in modules_shown():
        for part in module.account.lists:
            totals = partial(part.totals, lists.get(part.name, []))
            counts.update(answer_of(None, module.id, "account totals", totals, {}, failed))
    return dict(counts)


def _own_items(read: Callable[[AccountPage], list[AccountItem]], page: AccountPage) -> list[dict]:
    return [asdict(item) for item in read(page)[:page.limit]]


@router.get("/summary", response_model=AccountSummaryOut, response_model_exclude_unset=True)
def get_my_account_summary(
    response: Response, limit: Limit = 50, offset: Offset = 0, user: dict = Depends(require_session_authenticated),
):
    can_match_email = bool(user.get("email_verified"))
    raw_user_email = (user.get("email") or "").strip()
    email = raw_user_email if can_match_email else ""

    with pool.connection() as conn:
        contact = saved_contact.contact_details(conn, user["id"])
        # A link is saved even while the city sends no email, so it is only said to be sent when mail is set up.
        link_sent = not can_match_email and mail.is_set_up(conn) and verification_waiting(conn, user["id"], raw_user_email)
        rules = residency.load_settings(conn)
        stripe_row = conn.execute(
            "SELECT enabled, api_key FROM core_integrations WHERE provider = 'stripe'"
        ).fetchone()
        stripe_enabled = bool(
            stripe_row and stripe_row["enabled"] and decrypt_secret(stripe_row["api_key"] or "").strip()
            and not key_rejected(conn)
        )
        external_payment_url = get_external_payment_url(conn)
        failed: list[str] = []
        lists = _account_lists(AccountPage(conn, user, email, limit + 1, offset), failed)
        # The totals are of the newest rows, whichever page was asked for.
        first = AccountPage(conn, user, email, limit, 0)
        newest = _account_lists(first, failed) if offset else None
        module_lists = [
            {
                "id": m.id,
                "label": m.name,
                "items": answer_of(conn, m.id, "account items", partial(_own_items, m.account.items, first), [], failed),
            }
            for m in get_enabled_modules() if m.account.items
        ]
    lists = cut_pages(response, lists, limit, offset)
    counts = _account_counts(newest or lists, failed)

    return {
        "user": {
            "id": user["id"],
            "username": user["username"],
            "role": user["role"],
            "email": raw_user_email,
            "email_verified": can_match_email,
            "verification_sent": link_sent,
            "first_name": user.get("first_name") or "",
            "last_name": user.get("last_name") or "",
            **contact,
        },
        "address_checks": {key: rules[key] for key in ("enabled", "connections", "must_live_there")},
        "enabled_modules": sorted(get_enabled_module_ids()),
        "stripe_enabled": stripe_enabled,
        "external_payment_url": external_payment_url,
        "counts": counts,
        # The parts left out because of a fault, so the page does not pass them off as empty.
        "unavailable": [m.name for m in modules_shown() if m.id in failed],
        "module_lists": module_lists,
        **lists,
    }
