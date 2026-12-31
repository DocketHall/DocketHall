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

"""Utility accounts: records, transfers and applications."""

import uuid

from fastapi import APIRouter, Depends, Response
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, Field

from ...refusals import Conflict, NotFound, Refusal, TooMany
from ...values.dates import parse_optional_date
from ...values.bounded_types import Email, RequiredText
from ...values.money import format_cents, to_cents
from ...saving.ask_first import ask_first, ask_to_delete
from ...audit import record_audit
from ...auth.roles import has_permission
from ...auth.config import require_not_demo_mode
from ...auth.sessions import require_permission
from ...db import pool
from ...values.field_errors import field_error
from ...payments.bill_queries import give_bills_their_account
from ...registry import is_public_card_enabled
from . import queries
from .common import INSIDE, OUTSIDE, require_utilities_staff, row_to_account
from ...answers.paging import PAGE_SIZE, Limit, Offset, cut_page
from ...db.rows import Conn
from ...saving.writes import NOW
from ...answers import DeletedOut
from .staff_answers import AccountTransferOut, UtilityAccountOut


router = APIRouter()
lifecycle_router = APIRouter()

class UtilityAccountIn(BaseModel):
    account_number: RequiredText = Field(..., max_length=64)
    customer_name: RequiredText = Field(..., max_length=160)
    customer_email: Email = ""
    mailing_address_line1: str = Field("", max_length=200)
    mailing_address_line2: str = Field("", max_length=200)
    mailing_city: str = Field("", max_length=100)
    mailing_state: str = Field("", max_length=40)
    mailing_zip: str = Field("", max_length=20)
    paperless_only: bool = False
    service_address: str = Field("", max_length=240)
    billing_cycle: str = Field("1", max_length=32)
    meter_id: str = Field("", max_length=64)
    last_read_date: str = Field("", max_length=32)
    last_read_value: float = Field(default=0.0, ge=0, le=1_000_000_000, allow_inf_nan=False)
    previous_balance: float = Field(default=0.0, ge=-10_000_000, le=10_000_000, allow_inf_nan=False)
    gl_account_code: str = Field("", max_length=64)
    notes: str = Field("", max_length=2000)
    status: str = Field("active", max_length=16)
    parcel_id: str = Field("", max_length=64)
    outside_city: bool = False


class UtilityAccountPatchIn(BaseModel):
    customer_name: RequiredText | None = Field(None, max_length=160)
    customer_email: Email | None = None
    mailing_address_line1: str | None = Field(None, max_length=200)
    mailing_address_line2: str | None = Field(None, max_length=200)
    mailing_city: str | None = Field(None, max_length=100)
    mailing_state: str | None = Field(None, max_length=40)
    mailing_zip: str | None = Field(None, max_length=20)
    paperless_only: bool | None = None
    service_address: str | None = Field(None, max_length=240)
    billing_cycle: str | None = Field(None, max_length=32)
    meter_id: str | None = Field(None, max_length=64)
    last_read_date: str | None = Field(None, max_length=32)
    last_read_value: float | None = Field(default=None, ge=0, le=1_000_000_000, allow_inf_nan=False)
    previous_balance: float | None = Field(default=None, ge=-10_000_000, le=10_000_000, allow_inf_nan=False)
    gl_account_code: str | None = Field(None, max_length=64)
    notes: str | None = Field(None, max_length=2000)
    status: str | None = Field(None, max_length=16)
    parcel_id: str | None = Field(None, max_length=64)
    outside_city: bool = False  # like the others, changed only when sent


class AccountTransferIn(BaseModel):
    new_customer_name: RequiredText = Field(..., max_length=160)
    new_customer_email: Email = ""
    new_mailing_address_line1: str = Field("", max_length=200)
    new_mailing_address_line2: str = Field("", max_length=200)
    new_mailing_city: str = Field("", max_length=100)
    new_mailing_state: str = Field("", max_length=40)
    new_mailing_zip: str = Field("", max_length=20)
    new_account_number: str = Field("", max_length=64)
    final_read_value: float | None = Field(default=None, ge=0, le=1_000_000_000, allow_inf_nan=False)
    final_read_date: str = Field("", max_length=32)
    meter_replaced: bool = False  # or rolled over, so that its count started again
    paperless_only: bool = False
    notes: str = Field("", max_length=2000)


class AccountApplicationIn(BaseModel):
    customer_name: RequiredText = Field(..., max_length=160)
    customer_email: Email = ""
    mailing_address_line1: str = Field("", max_length=200)
    mailing_address_line2: str = Field("", max_length=200)
    mailing_city: str = Field("", max_length=100)
    mailing_state: str = Field("", max_length=40)
    mailing_zip: str = Field("", max_length=20)
    service_address: RequiredText = Field(..., max_length=240)
    parcel_id: str = Field("", max_length=64)
    meter_id: str = Field("", max_length=64)
    paperless_only: bool = False
    notes: str = Field("", max_length=2000)


@router.get("/accounts", response_model=list[UtilityAccountOut], response_model_exclude_unset=True)
def list_utility_accounts(response: Response, _: dict = Depends(require_utilities_staff), limit: Limit = PAGE_SIZE, offset: Offset = 0):
    with pool.connection() as conn:
        rows = queries.accounts_page(conn, limit=limit + 1, offset=offset)
        rows = cut_page(response, rows, limit, offset)
    return [row_to_account(r) for r in rows]


@router.post("/accounts", status_code=201, response_model=UtilityAccountOut, response_model_exclude_unset=True)
def create_utility_account(body: UtilityAccountIn, user: dict = Depends(require_utilities_staff)):
    acct = body.account_number.strip().upper()
    clean_email = body.customer_email
    read_on = parse_optional_date(body.last_read_date, field="last_read_date")
    with pool.connection() as conn:
        try:
            with conn.transaction():
                r = queries.insert_account(conn, {
                    "account_number": acct,
                    "customer_name": body.customer_name.strip(),
                    "customer_email": clean_email,
                    "mailing_address_line1": body.mailing_address_line1.strip(),
                    "mailing_address_line2": body.mailing_address_line2.strip(),
                    "mailing_city": body.mailing_city.strip(),
                    "mailing_state": body.mailing_state.strip(),
                    "mailing_zip": body.mailing_zip.strip(),
                    "paperless_only": bool(body.paperless_only),
                    "service_address": body.service_address.strip(),
                    "billing_cycle": body.billing_cycle.strip() or "1",
                    "meter_id": body.meter_id.strip(),
                    "last_read_date": read_on,
                    "last_read_value": body.last_read_value,
                    "previous_balance_cents": to_cents(body.previous_balance),
                    "gl_account_code": body.gl_account_code.strip(),
                    "notes": body.notes.strip(),
                    "status": body.status if body.status in ("active", "pending", "closed") else "active",
                    "parcel_id": body.parcel_id.strip(),
                    "outside_city": body.outside_city,
                    "opened_at": NOW,
                })
                give_bills_their_account(conn, {r["id"]: acct})
        except UniqueViolation:
            raise Conflict(f"Account {acct} already exists") from None
        record_audit(user["username"], "utilities.create_account", "utility_accounts", acct, f"Created utility account {acct}" + (f", {OUTSIDE.lower()}" if body.outside_city else ""), conn=conn)
    return row_to_account(r)


@router.patch("/accounts/{account_id}", response_model=UtilityAccountOut, response_model_exclude_unset=True)
def update_utility_account(account_id: int, body: UtilityAccountPatchIn, user: dict = Depends(require_utilities_staff)):
    updates = body.model_dump(exclude_unset=True, exclude_none=True, exclude={"previous_balance"})
    if body.previous_balance is not None:
        updates["previous_balance_cents"] = to_cents(body.previous_balance)
    if not updates:
        raise Refusal("No fields to update")
    if "status" in updates:
        clean_status = str(updates["status"] or "").strip()
        if clean_status not in ("active", "pending", "closed"):
            raise Refusal("Invalid account status")
        updates["status"] = clean_status
    if "customer_email" in updates:
        updates["customer_email"] = updates["customer_email"] or ""
    changes = {k: v.strip() if isinstance(v, str) else v for k, v in updates.items()}
    if "last_read_date" in changes:
        changes["last_read_date"] = parse_optional_date(changes["last_read_date"], field="last_read_date")
    with pool.connection() as conn, conn.transaction():
        before = queries.lock_side_of_city(conn, account_id)
        r = queries.edit_account(conn, account_id, changes)
        if not before or not r:
            raise NotFound("Account not found")
        moved = f"; now {(OUTSIDE if r['outside_city'] else INSIDE).lower()}" if r["outside_city"] != before["outside_city"] else ""
        record_audit(user["username"], "utilities.update_account", "utility_accounts", account_id, f"Updated utility account {r['account_number']}{moved}", conn=conn)
    return row_to_account(r)


def _balance_lost(cents: int) -> str:
    """What deleting an account with no open bill does to its balance."""
    if cents > 0:
        return f"It still owes {format_cents(cents)}, which is on no open bill. Nobody will be asked for it any more."
    return f"It has a credit of {format_cents(-cents)}, which the customer loses." if cents < 0 else ""


@router.delete("/accounts/{account_id}", response_model=DeletedOut, response_model_exclude_unset=True)
def delete_utility_account(account_id: int, user: dict = Depends(require_utilities_staff)):
    require_not_demo_mode("Deleting utility accounts")
    with pool.connection() as conn, conn.transaction():
        existing = queries.lock_account_to_delete(conn, account_id)
        if not existing:
            raise NotFound("Account not found")
        if existing["tax_certified_year"] is not None:
            raise Conflict("Cannot delete a utility account certified to property taxes")
        if queries.has_open_bill(conn, account_id):
            raise Conflict("Cannot delete a utility account with unpaid or partial bills")
        ask_to_delete(
            f"utility account {existing['account_number']}",
            because=["Its meter readings and details are deleted.", _balance_lost(existing["previous_balance_cents"])],
        )
        queries.delete_account(conn, account_id)
        record_audit(user["username"], "utilities.delete_account", "utility_accounts", str(account_id), f"Deleted utility account {existing['account_number']}", conn=conn)
    return {"deleted": True}


# ------------------------------------------------------------------ transfers, applications, late fees & tax certification
@lifecycle_router.post(
    "/accounts/{account_id}/transfer", status_code=201,
    response_model=AccountTransferOut, response_model_exclude_unset=True,
)
def transfer_utility_account(
    account_id: int,
    body: AccountTransferIn,
    user: dict = Depends(require_utilities_staff),
):
    """Close an outgoing resident's utility account at a meter/address and open a new account for the incoming resident."""
    with pool.connection() as conn, conn.transaction():
        old_r = queries.locked_account(conn, account_id)
        if not old_r:
            raise NotFound("Source utility account not found")
        old_acct = row_to_account(old_r)
        if old_acct["status"] == "closed":
            raise Refusal("Source account is already closed")

        final_read = body.final_read_value if body.final_read_value is not None else old_acct["last_read_value"]
        if final_read < old_acct["last_read_value"] and not body.meter_replaced:
            raise field_error(
                f"The final reading is lower than the last one on this account, {old_acct['last_read_value']:,.10g}. "
                "Check it. If the meter was replaced or started again from zero, say so.",
                "final_read_value",
            )
        final_date = parse_optional_date(body.final_read_date, field="final_read_date") or old_r["last_read_date"]
        queries.close_with_final_reading(conn, account_id, final_read, final_date)

        new_acct_num = body.new_account_number.strip().upper()
        if not new_acct_num:
            new_acct_num = f"{old_acct['account_number']}-{uuid.uuid4().hex[:4].upper()}"
        if queries.account_numbered(conn, new_acct_num) is not None:
            raise Conflict(f"Account {new_acct_num} already exists")
        balance = old_acct["previous_balance_cents"]
        ask_first(
            "transfer_account",
            f"Close account {old_acct['account_number']} and open a new one for {body.new_customer_name.strip()}?",
            because=[
                f"{old_acct['customer_name'] or 'The old account'} still owes {format_cents(balance)}, which stays on the closed account."
                if balance > 0 else "",
                f"{old_acct['customer_name'] or 'The old account'} has a credit of {format_cents(-balance)}, which stays on the closed account."
                if balance < 0 else "",
                "This cannot be undone.",
            ],
            button="Transfer account",
            danger=True,
        )

        try:
            new_r = queries.insert_account(conn, {
                "account_number": new_acct_num,
                "customer_name": body.new_customer_name,
                "customer_email": body.new_customer_email,
                "mailing_address_line1": body.new_mailing_address_line1.strip() or old_acct["service_address"],
                "mailing_address_line2": body.new_mailing_address_line2.strip(),
                "mailing_city": body.new_mailing_city.strip() or old_acct["mailing_city"],
                "mailing_state": body.new_mailing_state.strip() or old_acct["mailing_state"],
                "mailing_zip": body.new_mailing_zip.strip() or old_acct["mailing_zip"],
                "paperless_only": bool(body.paperless_only),
                "service_address": old_acct["service_address"],
                "billing_cycle": old_acct["billing_cycle"],
                "meter_id": old_acct["meter_id"],
                "last_read_date": final_date,
                "last_read_value": final_read,
                "previous_balance_cents": 0,
                "gl_account_code": old_acct["gl_account_code"],
                "notes": body.notes.strip() or f"Transferred from {old_acct['account_number']}",
                "status": "active",
                "parcel_id": old_acct["parcel_id"],
                "outside_city": old_acct["outside_city"],
                "opened_at": NOW,
                "transferred_from_account_id": account_id,
            })
            give_bills_their_account(conn, {new_r["id"]: new_acct_num})
        except UniqueViolation:
            raise Conflict(f"Account {new_acct_num} already exists") from None
        record_audit(
            user["username"],
            "utilities.transfer_account",
            "utility_accounts",
            new_acct_num,
            f"Transferred meter {old_acct['meter_id'] or old_acct['service_address']} from {old_acct['account_number']} to {new_acct_num}",
            conn=conn,
        )
    return {"closed_account_id": account_id, "new_account": row_to_account(new_r)}


# Counted for the account that applies, never by the name, email or address typed in, which may be somebody else's.
_MAX_PENDING_APPLICATIONS = 10


_MAX_PENDING_APPLICATIONS_PER_ADDRESS = 3


def _refuse_too_many_applications(conn: Conn, user_id: int, address: str) -> None:
    queries.lock_applications_of(conn, user_id)
    waiting = queries.waiting_applications(conn, user_id, address)
    if waiting["at_address"] >= _MAX_PENDING_APPLICATIONS_PER_ADDRESS:
        raise TooMany(
            "You already have several applications waiting for this service address. Contact the city to change one.",
        )
    if waiting["total"] >= _MAX_PENDING_APPLICATIONS:
        raise TooMany(
            f"You already have {_MAX_PENDING_APPLICATIONS} applications waiting. Wait for the city to review them.",
        )


@lifecycle_router.post(
    "/accounts/apply", status_code=201, response_model=UtilityAccountOut, response_model_exclude_unset=True,
)
def apply_for_utility_account(
    body: AccountApplicationIn,
    user: dict = Depends(require_permission("permits.submit", "utilities.manage")),
):
    """Submit a new resident utility account / service transfer application (pending clerk approval)."""
    require_not_demo_mode("Applying for utility accounts")
    is_mgr = has_permission(user, "utilities.manage")
    if not is_mgr and not is_public_card_enabled("utilities"):
        raise NotFound("Utility account applications are currently disabled")
    clean_email = body.customer_email or user.get("email") or ""
    clean_addr = body.service_address.strip()
    acct_num = f"APP-{uuid.uuid4().hex[:8].upper()}"
    with pool.connection() as conn, conn.transaction():
        if not is_mgr:
            _refuse_too_many_applications(conn, user["id"], clean_addr)
        r = queries.insert_account(conn, {
            "account_number": acct_num,
            "customer_name": body.customer_name.strip(),
            "customer_email": clean_email,
            "mailing_address_line1": body.mailing_address_line1.strip() or clean_addr,
            "mailing_address_line2": body.mailing_address_line2.strip(),
            "mailing_city": body.mailing_city.strip(),
            "mailing_state": body.mailing_state.strip(),
            "mailing_zip": body.mailing_zip.strip(),
            "paperless_only": bool(body.paperless_only),
            "service_address": clean_addr,
            "meter_id": body.meter_id.strip(),
            "parcel_id": body.parcel_id.strip(),
            "status": "pending",
            "notes": body.notes.strip(),
            "applicant_user_id": user["id"],
        })
        record_audit(user["username"], "utilities.apply_account", "utility_accounts", acct_num, f"Utility account application for {clean_addr}", conn=conn)
    return row_to_account(r)


@lifecycle_router.post(
    "/accounts/{account_id}/approve", response_model=UtilityAccountOut, response_model_exclude_unset=True,
)
def approve_utility_account(
    account_id: int,
    close_existing_at_address: bool = True,
    user: dict = Depends(require_utilities_staff),
):
    """Approve a pending application. Closing another customer's active account at the same meter or address must be confirmed."""
    with pool.connection() as conn, conn.transaction():
        r = queries.locked_account(conn, account_id)
        if not r:
            raise NotFound("Utility account not found")
        acct = row_to_account(r)
        if acct["status"] != "pending":
            raise Refusal("Only pending applications can be approved")

        prev_id = None
        carry_read = None
        carry_date = None
        carry_meter = ""
        carry_outside = False
        closed_prior_balance = 0
        if close_existing_at_address and (acct["meter_id"] or acct["service_address"]):
            prior = queries.lock_active_account_at(conn, account_id, acct["meter_id"], acct["service_address"])
            if prior:
                prior_label = f"{prior['account_number']} ({', '.join(x for x in (prior['customer_name'], prior['service_address'], prior['meter_id'] and f'meter {prior['meter_id']}') if x) or 'no customer name'})"
                closed_prior_balance = prior["previous_balance_cents"]
                owes = [f"It has an unpaid balance of {format_cents(closed_prior_balance)}, which stays owed."] if closed_prior_balance > 0 else []
                ask_first(
                    "close_prior_account",
                    f"Close active account {prior_label}?",
                    because=[*owes, "If that customer is staying, correct the application's meter ID or service address first."],
                    button="Close it and approve",
                    danger=True,
                )
                prev_id = prior["id"]
                carry_read = prior["last_read_value"]
                carry_date = prior["last_read_date"]
                carry_meter = (prior["meter_id"] or "").strip()
                carry_outside = prior["outside_city"]
                queries.close_account(conn, prior["id"])
        if prev_id is None:
            ask_first(
                "approve_account",
                f"Approve account {acct['account_number']} for {acct['customer_name']}?",
                because="It can be billed from then on. The applicant is not emailed. This cannot be undone.",
                button="Approve account",
            )
        updated = queries.activate_account(
            conn, account_id, prior_id=prev_id, reading=carry_read, read_on=carry_date, meter_id=carry_meter, outside_city=carry_outside,
        )
        record_audit(user["username"], "utilities.approve_account", "utility_accounts", acct["account_number"], f"Approved utility account {acct['account_number']}" + (f"; closed prior account {prior_label}" if prev_id is not None else "") + (f"; now {OUTSIDE.lower()}" if carry_outside and not acct["outside_city"] else ""), conn=conn)
    out = row_to_account(updated)
    if prev_id is not None:
        out["closed_prior_balance"] = closed_prior_balance
    return out
