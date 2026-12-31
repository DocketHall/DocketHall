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

from fastapi import APIRouter, Depends, HTTPException, Response
from psycopg import sql
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, Field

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
from .common import INSIDE, OUTSIDE, _ACCOUNT_COLS, require_utilities_staff, row_to_account
from ...answers.paging import PAGE_SIZE, Limit, Offset, cut_page
from ...db.rows import Conn, returned_row
from ...saving.writes import NOW, update_row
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
        rows = conn.execute(
            sql.SQL("SELECT {} FROM utility_accounts ORDER BY account_number ASC, id ASC LIMIT %s OFFSET %s").format(sql.SQL(_ACCOUNT_COLS)),
            (limit + 1, offset),
        ).fetchall()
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
                r = returned_row(conn.execute(
                    sql.SQL(
                        "INSERT INTO utility_accounts "
                        "(account_number, customer_name, customer_email, mailing_address_line1, mailing_address_line2, "
                        "mailing_city, mailing_state, mailing_zip, paperless_only, "
                        "service_address, billing_cycle, meter_id, last_read_date, last_read_value, previous_balance_cents, gl_account_code, notes, status, parcel_id, outside_city, opened_at) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, now()) RETURNING {}"
                    ).format(sql.SQL(_ACCOUNT_COLS)),
                    (
                        acct,
                        body.customer_name.strip(),
                        clean_email,
                        body.mailing_address_line1.strip(),
                        body.mailing_address_line2.strip(),
                        body.mailing_city.strip(),
                        body.mailing_state.strip(),
                        body.mailing_zip.strip(),
                        bool(body.paperless_only),
                        body.service_address.strip(),
                        body.billing_cycle.strip() or "1",
                        body.meter_id.strip(),
                        read_on,
                        body.last_read_value,
                        to_cents(body.previous_balance),
                        body.gl_account_code.strip(),
                        body.notes.strip(),
                        body.status if body.status in ("active", "pending", "closed") else "active",
                        body.parcel_id.strip(),
                        body.outside_city,
                    ),
                ))
                give_bills_their_account(conn, {r["id"]: acct})
        except UniqueViolation:
            raise HTTPException(status_code=409, detail=f"Account {acct} already exists") from None
        record_audit(user["username"], "utilities.create_account", "utility_accounts", acct, f"Created utility account {acct}" + (f", {OUTSIDE.lower()}" if body.outside_city else ""), conn=conn)
    return row_to_account(r)


@router.patch("/accounts/{account_id}", response_model=UtilityAccountOut, response_model_exclude_unset=True)
def update_utility_account(account_id: int, body: UtilityAccountPatchIn, user: dict = Depends(require_utilities_staff)):
    updates = body.model_dump(exclude_unset=True, exclude_none=True, exclude={"previous_balance"})
    if body.previous_balance is not None:
        updates["previous_balance_cents"] = to_cents(body.previous_balance)
    if not updates:
        raise HTTPException(status_code=400, detail="No fields to update")
    if "status" in updates:
        clean_status = str(updates["status"] or "").strip()
        if clean_status not in ("active", "pending", "closed"):
            raise HTTPException(status_code=400, detail="Invalid account status")
        updates["status"] = clean_status
    if "customer_email" in updates:
        updates["customer_email"] = updates["customer_email"] or ""
    changes = {k: v.strip() if isinstance(v, str) else v for k, v in updates.items()}
    if "last_read_date" in changes:
        changes["last_read_date"] = parse_optional_date(changes["last_read_date"], field="last_read_date")
    with pool.connection() as conn, conn.transaction():
        before = conn.execute("SELECT outside_city FROM utility_accounts WHERE id = %s FOR UPDATE", (account_id,)).fetchone()
        r = update_row(conn, "utility_accounts", {**changes, "updated_at": NOW}, {"id": account_id}, _ACCOUNT_COLS, shown=row_to_account)
        if not before or not r:
            raise HTTPException(status_code=404, detail="Account not found")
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
        existing = conn.execute(
            "SELECT account_number, tax_certified_year, previous_balance_cents FROM utility_accounts WHERE id = %s FOR UPDATE",
            (account_id,),
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Account not found")
        if existing["tax_certified_year"] is not None:
            raise HTTPException(status_code=409, detail="Cannot delete a utility account certified to property taxes")
        open_bill = conn.execute(
            "SELECT 1 FROM municipal_bills "
            "WHERE utility_account_id = %s AND payment_status IN ('unpaid', 'partial') LIMIT 1",
            (account_id,),
        ).fetchone()
        if open_bill:
            raise HTTPException(status_code=409, detail="Cannot delete a utility account with unpaid or partial bills")
        ask_to_delete(
            f"utility account {existing['account_number']}",
            because=["Its meter readings and details are deleted.", _balance_lost(existing["previous_balance_cents"])],
        )
        conn.execute("DELETE FROM utility_accounts WHERE id = %s", (account_id,))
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
        old_r = conn.execute(
            sql.SQL("SELECT {} FROM utility_accounts WHERE id = %s FOR UPDATE").format(sql.SQL(_ACCOUNT_COLS)),
            (account_id,),
        ).fetchone()
        if not old_r:
            raise HTTPException(status_code=404, detail="Source utility account not found")
        old_acct = row_to_account(old_r)
        if old_acct["status"] == "closed":
            raise HTTPException(status_code=400, detail="Source account is already closed")

        final_read = body.final_read_value if body.final_read_value is not None else old_acct["last_read_value"]
        if final_read < old_acct["last_read_value"] and not body.meter_replaced:
            raise field_error(
                f"The final reading is lower than the last one on this account, {old_acct['last_read_value']:,.10g}. "
                "Check it. If the meter was replaced or started again from zero, say so.",
                "final_read_value",
            )
        final_date = parse_optional_date(body.final_read_date, field="final_read_date") or old_r["last_read_date"]
        conn.execute(
            "UPDATE utility_accounts SET status = 'closed', closed_at = now(), "
            "last_read_value = %s, last_read_date = %s, updated_at = now() WHERE id = %s",
            (final_read, final_date, account_id),
        )

        new_acct_num = body.new_account_number.strip().upper()
        if not new_acct_num:
            new_acct_num = f"{old_acct['account_number']}-{uuid.uuid4().hex[:4].upper()}"
        if conn.execute("SELECT 1 FROM utility_accounts WHERE UPPER(account_number) = UPPER(%s)", (new_acct_num,)).fetchone():
            raise HTTPException(status_code=409, detail=f"Account {new_acct_num} already exists")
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
            new_r = returned_row(conn.execute(
                sql.SQL(
                    "INSERT INTO utility_accounts "
                    "(account_number, customer_name, customer_email, mailing_address_line1, mailing_address_line2, "
                    "mailing_city, mailing_state, mailing_zip, paperless_only, "
                    "service_address, billing_cycle, meter_id, last_read_date, last_read_value, "
                    "previous_balance_cents, gl_account_code, notes, status, parcel_id, outside_city, opened_at, transferred_from_account_id) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 0, %s, %s, 'active', %s, %s, now(), %s) "
                    "RETURNING {}"
                ).format(sql.SQL(_ACCOUNT_COLS)),
                (
                    new_acct_num,
                    body.new_customer_name,
                    body.new_customer_email,
                    body.new_mailing_address_line1.strip() or old_acct["service_address"],
                    body.new_mailing_address_line2.strip(),
                    body.new_mailing_city.strip() or old_acct["mailing_city"],
                    body.new_mailing_state.strip() or old_acct["mailing_state"],
                    body.new_mailing_zip.strip() or old_acct["mailing_zip"],
                    bool(body.paperless_only),
                    old_acct["service_address"],
                    old_acct["billing_cycle"],
                    old_acct["meter_id"],
                    final_date,
                    final_read,
                    old_acct["gl_account_code"],
                    body.notes.strip() or f"Transferred from {old_acct['account_number']}",
                    old_acct["parcel_id"],
                    old_acct["outside_city"],
                    account_id,
                ),
            ))
            give_bills_their_account(conn, {new_r["id"]: new_acct_num})
        except UniqueViolation:
            raise HTTPException(status_code=409, detail=f"Account {new_acct_num} already exists") from None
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
    conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"util_app_user:{user_id}",))
    waiting = returned_row(conn.execute(
        "SELECT COUNT(*) AS total, COUNT(*) FILTER (WHERE LOWER(service_address) = LOWER(%s)) AS at_address "
        "FROM utility_accounts WHERE status = 'pending' AND applicant_user_id = %s",
        (address, user_id),
    ))
    if waiting["at_address"] >= _MAX_PENDING_APPLICATIONS_PER_ADDRESS:
        raise HTTPException(
            status_code=429, detail="You already have several applications waiting for this service address. Contact the city to change one.",
        )
    if waiting["total"] >= _MAX_PENDING_APPLICATIONS:
        raise HTTPException(
            status_code=429, detail=f"You already have {_MAX_PENDING_APPLICATIONS} applications waiting. Wait for the city to review them.",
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
        raise HTTPException(status_code=404, detail="Utility account applications are currently disabled")
    clean_email = body.customer_email or user.get("email") or ""
    clean_addr = body.service_address.strip()
    acct_num = f"APP-{uuid.uuid4().hex[:8].upper()}"
    with pool.connection() as conn, conn.transaction():
        if not is_mgr:
            _refuse_too_many_applications(conn, user["id"], clean_addr)
        r = conn.execute(
            sql.SQL(
                "INSERT INTO utility_accounts "
                "(account_number, customer_name, customer_email, mailing_address_line1, mailing_address_line2, "
                "mailing_city, mailing_state, mailing_zip, paperless_only, "
                "service_address, meter_id, parcel_id, status, notes, applicant_user_id) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'pending', %s, %s) RETURNING {}"
            ).format(sql.SQL(_ACCOUNT_COLS)),
            (
                acct_num,
                body.customer_name.strip(),
                clean_email,
                body.mailing_address_line1.strip() or clean_addr,
                body.mailing_address_line2.strip(),
                body.mailing_city.strip(),
                body.mailing_state.strip(),
                body.mailing_zip.strip(),
                bool(body.paperless_only),
                clean_addr,
                body.meter_id.strip(),
                body.parcel_id.strip(),
                body.notes.strip(),
                user["id"],
            ),
        ).fetchone()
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
        r = conn.execute(
            sql.SQL("SELECT {} FROM utility_accounts WHERE id = %s FOR UPDATE").format(sql.SQL(_ACCOUNT_COLS)),
            (account_id,),
        ).fetchone()
        if not r:
            raise HTTPException(status_code=404, detail="Utility account not found")
        acct = row_to_account(r)
        if acct["status"] != "pending":
            raise HTTPException(status_code=400, detail="Only pending applications can be approved")

        prev_id = None
        carry_read = None
        carry_date = None
        carry_meter = ""
        carry_outside = False
        closed_prior_balance = 0
        if close_existing_at_address and (acct["meter_id"] or acct["service_address"]):
            prior = conn.execute(
                "SELECT id, last_read_value, last_read_date, meter_id, previous_balance_cents, account_number, customer_name, service_address, outside_city "
                "FROM utility_accounts "
                "WHERE id <> %s AND status = 'active' "
                "AND ((%s <> '' AND meter_id = %s) OR (%s <> '' AND LOWER(service_address) = LOWER(%s))) "
                "ORDER BY id DESC LIMIT 1 FOR UPDATE",
                (account_id, acct["meter_id"], acct["meter_id"], acct["service_address"], acct["service_address"]),
            ).fetchone()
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
                conn.execute(
                    "UPDATE utility_accounts SET status = 'closed', closed_at = now(), updated_at = now() WHERE id = %s",
                    (prev_id,),
                )
        if prev_id is None:
            ask_first(
                "approve_account",
                f"Approve account {acct['account_number']} for {acct['customer_name']}?",
                because="It can be billed from then on. The applicant is not emailed. This cannot be undone.",
                button="Approve account",
            )
        updated = conn.execute(
            sql.SQL(
                "UPDATE utility_accounts SET status = 'active', opened_at = COALESCE(opened_at, now()), "
                "transferred_from_account_id = COALESCE(transferred_from_account_id, %s), "
                "last_read_value = COALESCE(%s, last_read_value), "
                "last_read_date = COALESCE(%s, last_read_date), "
                "meter_id = CASE WHEN meter_id = '' AND %s <> '' THEN %s ELSE meter_id END, "
                "outside_city = outside_city OR %s, "
                "updated_at = now() "
                "WHERE id = %s RETURNING {}"
            ).format(sql.SQL(_ACCOUNT_COLS)),
            (prev_id, carry_read, carry_date, carry_meter, carry_meter, carry_outside, account_id),
        ).fetchone()
        record_audit(user["username"], "utilities.approve_account", "utility_accounts", acct["account_number"], f"Approved utility account {acct['account_number']}" + (f"; closed prior account {prior_label}" if prev_id is not None else "") + (f"; now {OUTSIDE.lower()}" if carry_outside and not acct["outside_city"] else ""), conn=conn)
    out = row_to_account(updated)
    if prev_id is not None:
        out["closed_prior_balance"] = closed_prior_balance
    return out
