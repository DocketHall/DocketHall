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

from .paging import Limit, Offset, cut_pages
from .audit import record_audit
from .auth.sessions import verify_recent_reauth_for_user, issue_email_verification_token, require_authenticated
from .auth.config import require_not_demo_mode
from .auth.session_queries import drop_verification_tokens, verification_waiting
from .user_queries import drop_reset_tokens
from .email_addresses import validate_optional_email
from .crypto import decrypt_secret
from .field_errors import field_error
from .phone_numbers import validate_phone_field
from .db import pool
from .module_answers import answer_of
from .module_parts import AccountItem, AccountPage
from .money import parse_fee_cents
from .payments.my_bills import bills_for_email
from .rows import Row, require_row, returned_row
from .stripe_api import get_external_payment_url, key_rejected
from .registry import get_all_registered_modules, get_enabled_module_ids, get_enabled_modules, modules_shown
from .mail import get_app_base_url
from .storage import remove_storage_objects
from . import mail, rate_limit, residency, saved_contact, tenancy

router = APIRouter(prefix="/api/my-account", tags=["my-account"])


class ProfileUpdateIn(BaseModel):
    email: str | None = Field(None, max_length=254)
    first_name: str | None = Field(None, max_length=100)
    last_name: str | None = Field(None, max_length=100)
    phone: str | None = Field(None, max_length=40)
    preferred_contact: Literal["", "email", "phone", "text"] | None = None

    _phone = field_validator("phone")(validate_phone_field)


def _filled(value: str) -> str:
    if not value.strip():
        raise ValueError("This is required")
    return value.strip()


class AddressIn(BaseModel):
    label: str = Field(..., max_length=60)
    # Together they fit the 300 characters that forms take for an address.
    line1: str = Field(..., max_length=100)
    line2: str = Field("", max_length=60)
    city: str = Field(..., max_length=60)
    state: str = Field(..., max_length=2)
    zip_code: str = Field(..., max_length=10)
    connection: Literal["owner", "renter", "manager", "business", "other"]
    is_mailing: bool = False

    _required = field_validator("label", "line1", "city", "state", "zip_code")(_filled)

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


def _check_preferred_contact(body: ProfileUpdateIn, saved: Row) -> None:
    """A call or a text needs a number, whichever of the two was changed."""
    phone = saved["phone"] if body.phone is None else body.phone
    preferred = saved["preferred_contact"] if body.preferred_contact is None else body.preferred_contact
    if preferred in ("phone", "text") and not phone:
        raise field_error("Add a phone number, or choose another way to be contacted", "phone")


@router.put("/profile")
def update_my_profile(body: ProfileUpdateIn, request: Request, user: dict = Depends(require_authenticated)):
    require_not_demo_mode("Updating account profile")
    if not body.model_dump(exclude_none=True):
        raise HTTPException(status_code=400, detail="No profile fields to update")
    user_id = _own_account(user)
    new_email: str | None = None
    if body.email is not None:
        try:
            new_email = validate_optional_email(body.email or "")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    new_first = body.first_name.strip() if body.first_name is not None else None
    new_last = body.last_name.strip() if body.last_name is not None else None

    try:
        with pool.connection() as conn, conn.transaction():
            # Locked until the update commits, so the comparison cannot go stale.
            saved = require_row(conn.execute(
                "SELECT email, phone, preferred_contact FROM users WHERE id = %s FOR UPDATE", (user_id,)
            ).fetchone())
            _check_preferred_contact(body, saved)
            cur_email = saved["email"] or ""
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
            updated = returned_row(conn.execute(
                "UPDATE users SET "
                "email = COALESCE(%s, email), "
                "email_verified = CASE WHEN %s THEN FALSE ELSE email_verified END, "
                "first_name = COALESCE(%s, first_name), "
                "last_name = COALESCE(%s, last_name), "
                "phone = COALESCE(%s, phone), "
                "preferred_contact = COALESCE(%s, preferred_contact) "
                "WHERE id = %s RETURNING email, email_verified, first_name, last_name, phone, preferred_contact",
                (new_email, email_changed, new_first, new_last, body.phone, body.preferred_contact, user_id),
            ))
            if email_changed:
                drop_verification_tokens(conn, user_id)
                drop_reset_tokens(conn, user_id)
    except UniqueViolation as exc:
        raise HTTPException(status_code=409, detail="Email address is already in use") from exc
    record_audit(user["username"], "user.profile_updated", "users", user["id"], "Updated account profile")
    return {
        "id": user["id"],
        "username": user["username"],
        "role": user["role"],
        "email": updated["email"],
        "email_verified": updated["email_verified"],
        "first_name": updated["first_name"],
        "last_name": updated["last_name"],
        "phone": updated["phone"],
        "preferred_contact": updated["preferred_contact"],
    }


def _not_in_a_demo() -> None:
    """Asked before the address is checked, so that a demo gives the real reason."""
    require_not_demo_mode("Changing saved addresses")


@router.post("/addresses", status_code=201, dependencies=[Depends(_not_in_a_demo)])
def add_my_address(body: AddressIn, user: dict = Depends(require_authenticated)):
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


@router.put("/addresses/{address_id}", dependencies=[Depends(_not_in_a_demo)])
def change_my_address(address_id: int, body: AddressIn, user: dict = Depends(require_authenticated)):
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


@router.delete("/addresses/{address_id}", dependencies=[Depends(_not_in_a_demo)])
def delete_my_address(address_id: int, user: dict = Depends(require_authenticated)):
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
        "unpaid_items": sum(1 for b in lists["bills"] if parse_fee_cents(b["balance_due"]) > 0),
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


@router.get("/summary")
def get_my_account_summary(
    response: Response, limit: Limit = 50, offset: Offset = 0, user: dict = Depends(require_authenticated),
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
