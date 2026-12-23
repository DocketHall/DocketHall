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

"""Municipal bills: lookup, records and payments recorded by staff."""

import hmac
import json
import re
import secrets
import uuid
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from psycopg import sql
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, ConfigDict, Field, field_validator

from .. import mail
from ..audit import record_audit
from ..auth.sessions import current_user, require_permission
from ..auth.roles import has_permission
from ..auth.config import require_not_demo_mode
from ..blog_utils import validate_email_field
from ..db import pool
from ..money import parse_fee_cents
from ..rate_limit import LoginAttemptTracker, get_client_ip, is_rate_limiting_enabled
from ..registry import is_public_card_enabled, require_public_card_enabled
from ..utility_balances import carry_charge_forward, lock_utility_accounts, sync_utility_account_balance
from .schema import normalize_date
from ..paging import cut_page
from .models import BillOut, DeletedOut


router = APIRouter()
payment_router = APIRouter()
contest_router = APIRouter()

BillType = Literal["utility", "citation", "license", "misc"]


BillStatus = Literal["unpaid", "paid", "waived"]


_BILL_AMOUNT_RE = re.compile(r"^\$?\s*\d[\d,]*(?:\.\d{1,2})?$")


_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class BillLineItemIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str = Field(..., min_length=1, max_length=200)
    amount: str = Field(default="", max_length=32)

    @field_validator("label")
    @classmethod
    def _clean_label(cls, v: str) -> str:
        clean = v.strip()
        if not clean:
            raise ValueError("Line item label cannot be empty")
        return clean

    @field_validator("amount")
    @classmethod
    def _clean_amount(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            return ""
        if not _BILL_AMOUNT_RE.match(cleaned):
            raise ValueError("Invalid line item amount format")
        cents = parse_fee_cents(cleaned)
        if cents < 0:
            raise ValueError("Line item amount cannot be negative")
        return f"${cents / 100:.2f}"


class BillIn(BaseModel):
    reference_number: str = Field(default="", max_length=64)
    bill_type: BillType = "utility"
    account_number: str = Field(default="", max_length=64)
    payer_name: str = Field(default="", max_length=160)
    payer_email: str = Field(default="", max_length=254)
    service_address: str = Field(default="", max_length=240)
    description: str = Field(default="", max_length=500)
    amount_due: str = Field(default="", max_length=32)
    due_date: str = Field(default="", max_length=32)
    notes: str = Field(default="", max_length=2000)
    gl_account_code: str = Field(default="", max_length=64)
    line_items: list[BillLineItemIn] | None = Field(default=None, max_length=100)

    _validate_payer_email = field_validator("payer_email")(validate_email_field)


class BillPatchIn(BaseModel):
    bill_type: BillType | None = None
    account_number: str | None = Field(default=None, max_length=64)
    payer_name: str | None = Field(default=None, max_length=160)
    payer_email: str | None = Field(default=None, max_length=254)
    service_address: str | None = Field(default=None, max_length=240)
    description: str | None = Field(default=None, max_length=500)
    amount_due: str | None = Field(default=None, max_length=32)
    due_date: str | None = Field(default=None, max_length=32)
    payment_status: BillStatus | None = None
    payment_method: str | None = Field(default=None, max_length=64)
    payment_ref: str | None = Field(default=None, max_length=128)
    notes: str | None = Field(default=None, max_length=2000)
    amount_paid: str | None = Field(default=None, max_length=32)
    dispute_status: str | None = Field(default=None, max_length=32)
    dispute_notes: str | None = Field(default=None, max_length=2000)
    gl_account_code: str | None = Field(default=None, max_length=64)
    line_items: list[BillLineItemIn] | None = Field(default=None, max_length=100)

    _validate_payer_email = field_validator("payer_email")(validate_email_field)


_PUBLIC_SAFE_META_KEYS = {
    "billing_period",
    "period_start",
    "period_end",
    "statement_date",
    "cycle",
    "meter_number",
    "previous_reading",
    "current_reading",
    "usage",
    "usage_units",
    "rate_tier",
    "service_type",
    "account_type",
    "ordinance_section",
}


def row_to_bill(r, include_private: bool = True) -> dict:
    raw_meta = r["statement_meta"] if isinstance(r["statement_meta"], dict) else {}
    stmt_meta = (
        raw_meta
        if include_private
        else {k: v for k, v in raw_meta.items() if str(k).lower() in _PUBLIC_SAFE_META_KEYS}
    )
    out = {
        "id": r["id"],
        "reference_number": r["reference_number"],
        "bill_type": r["bill_type"],
        "account_number": r["account_number"],
        "service_address": r["service_address"],
        "description": r["description"],
        "amount_due": r["amount_due"],
        "due_date": r["due_date"],
        "payment_status": r["payment_status"],
        "paid_at": r["paid_at"].isoformat() if r["paid_at"] else None,
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        "line_items": r["line_items"] if isinstance(r["line_items"], list) else [],
        "amount_paid": r["amount_paid"] or "",
        "late_fee_applied": bool(r["late_fee_applied"]),
        "dispute_status": r["dispute_status"] or "",
        "gl_account_code": r["gl_account_code"] or "",
        "statement_meta": stmt_meta,
    }
    if include_private:
        out.update({
            "payer_name": r["payer_name"],
            "payer_email": r["payer_email"],
            "payment_method": r["payment_method"],
            "payment_ref": r["payment_ref"],
            "mail_provider": r["mail_provider"] or "",
            "mail_job_id": r["mail_job_id"] or "",
            "mail_status": r["mail_status"] or "",
            "mailed_at": r["mailed_at"].isoformat() if r["mailed_at"] else None,
            "notes": r["notes"],
            "created_by": r["created_by"],
            "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
            "dispute_notes": r["dispute_notes"] or "",
        })
    return out


_BILL_COLS = (
    "id, reference_number, bill_type, account_number, payer_name, payer_email, "
    "service_address, description, amount_due, due_date, payment_status, paid_at, "
    "payment_method, payment_ref, notes, created_by, created_at, updated_at, "
    "line_items, amount_paid, late_fee_applied, dispute_status, dispute_notes, gl_account_code, statement_meta, "
    "mail_provider, mail_job_id, mail_status, mailed_at"
)


_STREET_NUMBER_RE = re.compile(r"^(\d+[a-z]?)\b")


_NAME_SUFFIXES = frozenset({"jr", "sr", "ii", "iii", "iv", "v", "md", "phd", "esq"})


_BUSINESS_SUFFIXES = frozenset({"llc", "inc", "co", "corp", "ltd", "lp", "llp", "company", "corporation", "trust"})


def _matches_last_name(payer_name: str, value: str) -> bool:
    """Match a person's last name (or full name), or a business's full name."""
    head, comma, tail = payer_name.partition(",")

    def words(text: str) -> list[str]:
        return [w for w in (t.strip(".,") for t in text.lower().split()) if w]

    if comma and any(w not in _NAME_SUFFIXES | _BUSINESS_SUFFIXES for w in words(tail)):
        return value == " ".join(words(head))  # "Doe, Jane"
    name = words(payer_name)
    is_business = bool(name) and name[-1] in _BUSINESS_SUFFIXES
    while name and name[-1] in _NAME_SUFFIXES | _BUSINESS_SUFFIXES:
        name.pop()
    full = " ".join(name)
    if not full:
        return False
    return value == full or (not is_business and full.endswith(f" {value}"))


def _clean_proof(value: str) -> str:
    return " ".join(w for w in (t.strip(".,") for t in (value or "").lower().split()) if w)


def _bill_amounts_cents(row) -> set[int]:
    """Amounts a customer may read off this bill: billed, still owed, and billed before a late fee."""
    due = parse_fee_cents(row["amount_due"])
    items = row["line_items"] if isinstance(row["line_items"], list) else []
    late = sum(parse_fee_cents(i.get("amount")) for i in items if isinstance(i, dict) and i.get("label") == "Past-Due Late Fee")
    paid = parse_fee_cents(row["amount_paid"])
    return {c for c in (due, due - late, due - paid) if c > 0}


def _matches_bill_amount(row, verify: str) -> bool:
    v = (verify or "").strip()
    return bool(_BILL_AMOUNT_RE.match(v)) and parse_fee_cents(v) in _bill_amounts_cents(row)


def _account_is_in_reference(row) -> bool:
    """A citation's reference may be built from its complaint number, which then proves nothing more."""
    account = (row["account_number"] or "").strip().upper()
    return bool(row["bill_type"] == "citation" and account and account in (row["reference_number"] or "").upper())


def _matches_bill_verify(row, verify: str) -> bool:
    """Verify the second detail given with a reference number.

    Accepts the account number, street number, customer's last name (or business name), or billed
    amount. A ZIP code proves too little: most customers in a small city share one. Fines are often a
    standard amount, so a citation's amount counts only when the citation has no other detail on file.
    """
    v = _clean_proof(verify)
    if not v:
        return False
    account = "" if _account_is_in_reference(row) else _clean_proof(row["account_number"])
    if account and hmac.compare_digest(v.encode(), account.encode()):
        return True
    street = _STREET_NUMBER_RE.match((row["service_address"] or "").strip().lower())
    if street and v == street.group(1):
        return True
    if len(v) > 1 and _matches_last_name(row["payer_name"] or "", v):
        return True
    has_other_detail = bool(account or street or (row["payer_name"] or "").strip())
    return (row["bill_type"] == "utility" or not has_other_detail) and _matches_bill_amount(row, verify)


# An account lookup may be verified with the amount of one of this many newest bills.
_RECENT_BILLS_FOR_PROOF = 3


def _matches_account_verify(rows, verify: str) -> bool:
    """Verify an account lookup with something printed on one of its bills: a reference number or recent amount."""
    v = (verify or "").strip().upper()
    if not v:
        return False
    if any(hmac.compare_digest(v.encode(), str(r["reference_number"] or "").strip().upper().encode()) for r in rows):
        return True
    newest = sorted((r for r in rows if r["bill_type"] == "utility"), key=lambda r: r["id"], reverse=True)
    return any(_matches_bill_amount(r, verify) for r in newest[:_RECENT_BILLS_FOR_PROOF])


# Wrong second details are counted per bill or account as well as per address, so spreading guesses
# over many addresses does not help.
_lookup_failures = LoginAttemptTracker(max_failures=5, account_max_failures=15, lockout_sec=900)


def _check_lookup_lock(term: str, request: Request) -> None:
    if not is_rate_limiting_enabled():
        return
    wait = _lookup_failures.is_locked(f"bill:{term.strip()}", get_client_ip(request))
    if wait:
        raise HTTPException(
            status_code=429,
            detail="Too many attempts for this bill or account. Try again in 15 minutes, or contact the city.",
            headers={"Retry-After": str(wait)},
        )


def _record_lookup_failure(term: str, request: Request) -> None:
    if is_rate_limiting_enabled():
        _lookup_failures.record_failure(f"bill:{term.strip()}", get_client_ip(request))


def _owns_bill(user: dict | None, row) -> bool:
    """The signed-in customer whose verified email address is on the bill."""
    email = ((user or {}).get("email") or "").strip().lower()
    return bool(email and (user or {}).get("email_verified") and email == (row["payer_email"] or "").strip().lower())


def pay_link(reference_number: str) -> str:
    """Pay Bills page with the reference filled in; the customer adds the second detail."""
    return f"/pay?ref={quote(reference_number, safe='')}"


def lookup_hint(bill_type: str, reference_number: str) -> str:
    """How to find an emailed bill online."""
    details = "account number, street number, or last name" + (", or the amount billed" if bill_type == "utility" else "")
    return f"Look up and pay online with Reference #{reference_number} and one more detail from your bill: your {details}."


BILL_VERIFY_REQUIRED = "Bill not found. Check the reference number and the second detail from your bill."


def load_verified_public_bill(conn, reference_number: str, verify: str, request: Request):
    """The bill with this reference, for its signed-in owner or anyone who also knows a second detail."""
    term = reference_number.strip()
    row = conn.execute(
        sql.SQL("SELECT {} FROM municipal_bills WHERE UPPER(reference_number) = UPPER(%s)").format(sql.SQL(_BILL_COLS)),
        (term,),
    ).fetchone()
    if row and _owns_bill(current_user(request), row):
        return row
    _check_lookup_lock(term, request)
    if row and _matches_bill_verify(row, verify):
        return row
    if verify.strip():
        _record_lookup_failure(term, request)
    raise HTTPException(status_code=404, detail=BILL_VERIFY_REQUIRED)


@router.get("/bills/public-lookup", response_model=list[BillOut], response_model_exclude_unset=True)
def public_lookup_bills(
    request: Request,
    q: str = Query(..., min_length=3, max_length=64),
    verify: str = Query("", max_length=64),
):
    """Public lookup of utility bills and citations.

    A reference number needs a second detail from the bill. An account number needs one of the account's
    reference numbers or a recent amount. The signed-in customer named on a bill needs neither.
    """
    allow_util = is_public_card_enabled("utilities")
    allow_cit = is_public_card_enabled("citations")
    if not allow_util and not allow_cit:
        raise HTTPException(status_code=404, detail="Public billing lookup is disabled")
    term = q.strip()
    if len(term) < 3:
        raise HTTPException(status_code=400, detail="Enter at least 3 characters")
    user = current_user(request)
    with pool.connection() as conn:
        ref_rows = conn.execute(
            sql.SQL("SELECT {} FROM municipal_bills WHERE UPPER(reference_number) = UPPER(%s)").format(
                sql.SQL(_BILL_COLS)
            ),
            (term,),
        ).fetchall()
        acct_rows = conn.execute(
            sql.SQL(
                "SELECT {} FROM municipal_bills "
                "WHERE account_number != '' AND UPPER(account_number) = UPPER(%s) "
                "ORDER BY (payment_status IN ('unpaid', 'partial')) DESC, id DESC LIMIT 20"
            ).format(sql.SQL(_BILL_COLS)),
            (term,),
        ).fetchall()
    acct_rows = [r for r in acct_rows if not _account_is_in_reference(r)]
    rows = [r for r in ref_rows if _owns_bill(user, r)] or [r for r in acct_rows if _owns_bill(user, r)]
    if not rows:
        _check_lookup_lock(term, request)
        rows = [r for r in ref_rows if _matches_bill_verify(r, verify)]
        if not rows and _matches_account_verify(acct_rows, verify):
            rows = acct_rows
        if not rows and verify.strip():
            _record_lookup_failure(term, request)
    return [
        row_to_bill(r, include_private=False)
        for r in rows
        if (r["bill_type"] == "utility" and allow_util) or (r["bill_type"] == "citation" and allow_cit)
    ]


def require_billing_staff(user: dict = Depends(require_permission("settings.manage", "utilities.manage", "citations.manage", "licensing.manage"))) -> dict:
    return user


_ALL_BILL_TYPES = frozenset({"utility", "citation", "license", "misc"})


_TERMINAL_BILL_STATUSES = frozenset({"paid", "certified_to_tax", "rolled_over"})


_VALID_DISPUTE_STATUSES = frozenset({"", "none", "contested", "upheld", "dismissed", "waived"})


def bill_types_allowed_for(user: dict) -> set[str]:
    if has_permission(user, "settings.manage"):
        return set(_ALL_BILL_TYPES)
    allowed: set[str] = set()
    if has_permission(user, "utilities.manage"):
        allowed.add("utility")
    if has_permission(user, "citations.manage"):
        allowed.add("citation")
    if has_permission(user, "licensing.manage"):
        allowed.update(("license", "misc"))
    return allowed


def bill_ledger_route(bill_type: str) -> str:
    """Workspace page (without the /app/ prefix) whose ledger lists this type of bill."""
    return {"utility": "utilities-manage/ledger", "citation": "citations-manage"}.get(bill_type, "license-fees")


def parse_bill_types(raw: str) -> list[str]:
    """Bill types from a query value such as "license" or "license,misc"."""
    return sorted({t.strip().lower() for t in (raw or "").split(",") if t.strip()})


def require_bill_type_permission(user: dict, bill_type: str) -> None:
    btype = (bill_type or "").strip().lower()
    if btype not in bill_types_allowed_for(user):
        raise HTTPException(status_code=403, detail=f"Insufficient permissions for {btype or 'this'} billing")


@router.get("/bills", response_model=list[BillOut], response_model_exclude_unset=True)
def list_bills(
    response: Response,
    bill_type: str = "",
    payment_status: str = "",
    q: str = "",
    dispute_status: Literal["", "contested", "resolved", "any"] = "",
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
    offset: Annotated[int, Query(ge=0)] = 0,
    user: dict = Depends(require_billing_staff),
):
    allowed = bill_types_allowed_for(user)
    if not allowed:
        return []
    clauses = [sql.SQL("bill_type = ANY(%s)")]
    params: list = [sorted(allowed)]
    req_types = parse_bill_types(bill_type)
    if req_types:
        for req_type in req_types:
            require_bill_type_permission(user, req_type)
        clauses.append(sql.SQL("bill_type = ANY(%s)"))
        params.append(req_types)
    if payment_status:
        clauses.append(sql.SQL("payment_status = %s"))
        params.append(payment_status.strip())
    if dispute_status == "contested":
        clauses.append(sql.SQL("dispute_status = 'contested'"))
    elif dispute_status == "resolved":
        clauses.append(sql.SQL("dispute_status IN ('upheld', 'dismissed', 'waived')"))
    elif dispute_status == "any":
        clauses.append(sql.SQL("dispute_status <> ''"))
    if q.strip():
        like = f"%{q.strip()}%"
        clauses.append(
            sql.SQL(
                "(reference_number ILIKE %s OR account_number ILIKE %s OR payer_name ILIKE %s "
                "OR payer_email ILIKE %s OR service_address ILIKE %s OR description ILIKE %s)"
            )
        )
        params.extend([like, like, like, like, like, like])
    where_sql = sql.SQL(" AND ").join(clauses)
    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL("SELECT {} FROM municipal_bills WHERE {} ORDER BY id DESC LIMIT %s OFFSET %s").format(
                sql.SQL(_BILL_COLS), where_sql
            ),
            (*params, limit + 1, offset),
        ).fetchall()
        rows = cut_page(response, rows, limit, offset)
    return [row_to_bill(r, include_private=True) for r in rows]


@router.post("/bills", status_code=201, response_model=BillOut, response_model_exclude_unset=True)
def create_bill(body: BillIn, user: dict = Depends(require_billing_staff)):
    require_bill_type_permission(user, body.bill_type)
    clean_amount_due = validate_bill_amount(body.amount_due, field_name="amount_due", allow_zero=False)
    clean_due = _validate_optional_iso_date(body.due_date, "due_date")
    line_items_json = json.dumps([li.model_dump() for li in (body.line_items or [])])
    prefix_map = {"utility": "UTIL", "citation": "CIT", "license": "LIC", "misc": "FEE"}
    prefix = prefix_map.get(body.bill_type, "BILL")
    ref = body.reference_number.strip().upper()
    try:
        with pool.connection() as conn, conn.transaction():
            if not ref:
                with conn.transaction():
                    tmp_ref = f"{prefix}-TMP-{uuid.uuid4().hex[:8].upper()}"
                    inserted = conn.execute(
                        "INSERT INTO municipal_bills "
                        "(reference_number, bill_type, account_number, payer_name, payer_email, "
                        "service_address, description, amount_due, due_date, notes, created_by, gl_account_code, line_items) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb) "
                        "RETURNING id",
                        (
                            tmp_ref,
                            body.bill_type,
                            body.account_number.strip(),
                            body.payer_name.strip(),
                            body.payer_email.strip(),
                            body.service_address.strip(),
                            body.description.strip(),
                            clean_amount_due,
                            clean_due,
                            body.notes.strip(),
                            user["username"],
                            body.gl_account_code.strip(),
                            line_items_json,
                        ),
                    ).fetchone()
                    ref = f"{prefix}-{inserted[0]:05d}-{secrets.token_hex(4).upper()}"
                    row = conn.execute(
                        sql.SQL("UPDATE municipal_bills SET reference_number = %s WHERE id = %s RETURNING {}").format(
                            sql.SQL(_BILL_COLS)
                        ),
                        (ref, inserted[0]),
                    ).fetchone()
            else:
                row = conn.execute(
                    sql.SQL(
                        "INSERT INTO municipal_bills "
                        "(reference_number, bill_type, account_number, payer_name, payer_email, "
                        "service_address, description, amount_due, due_date, notes, created_by, gl_account_code, line_items) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb) "
                        "RETURNING {}"
                    ).format(sql.SQL(_BILL_COLS)),
                    (
                        ref,
                        body.bill_type,
                        body.account_number.strip(),
                        body.payer_name.strip(),
                        body.payer_email.strip(),
                        body.service_address.strip(),
                        body.description.strip(),
                        clean_amount_due,
                        clean_due,
                        body.notes.strip(),
                        user["username"],
                        body.gl_account_code.strip(),
                        line_items_json,
                    ),
                ).fetchone()
            if body.bill_type == "utility" and body.account_number.strip():
                carry_charge_forward(conn, body.account_number.strip(), Decimal(parse_fee_cents(clean_amount_due)) / 100)
    except UniqueViolation:
        raise HTTPException(status_code=409, detail=f"Reference number '{ref}' already exists") from None
    record_audit(user["username"], "bill.created", "municipal_bills", row["id"], f"Created {body.bill_type} bill {ref}")
    return row_to_bill(row, include_private=True)


def _validate_optional_iso_date(raw: str | None, field_name: str = "due_date") -> str:
    cleaned = (raw or "").strip()
    if not cleaned:
        return ""
    if not _ISO_DATE_RE.match(cleaned):
        raise HTTPException(status_code=400, detail=f"Invalid {field_name} format; expected YYYY-MM-DD")
    try:
        date.fromisoformat(cleaned)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid {field_name} date; expected YYYY-MM-DD") from exc
    return cleaned


def validate_bill_amount(raw: str, *, field_name: str, allow_zero: bool = False) -> str:
    cleaned = raw.strip()
    if not cleaned:
        if allow_zero:
            return ""
        raise HTTPException(status_code=400, detail=f"{field_name} must be a positive dollar amount")
    if not _BILL_AMOUNT_RE.match(cleaned):
        raise HTTPException(status_code=400, detail=f"Invalid {field_name} format")
    cents = parse_fee_cents(cleaned)
    if cents < 0 or (not allow_zero and cents <= 0):
        raise HTTPException(status_code=400, detail=f"{field_name} must be a positive dollar amount")
    return f"${cents / 100:.2f}"


@router.patch("/bills/{bill_id}", response_model=BillOut, response_model_exclude_unset=True)
def update_bill(  # noqa: C901, PLR0912, PLR0915
    bill_id: int,
    body: BillPatchIn,
    user: dict = Depends(require_billing_staff),
):
    clean_due_amt = validate_bill_amount(body.amount_due, field_name="amount_due", allow_zero=False) if body.amount_due is not None else None
    clean_paid_amt = validate_bill_amount(body.amount_paid, field_name="amount_paid", allow_zero=True) if body.amount_paid is not None else None
    if body.due_date is not None:
        _validate_optional_iso_date(body.due_date, "due_date")
    normalized_dispute: str | None = None
    if body.dispute_status is not None:
        dstat = body.dispute_status.strip().lower()
        if dstat not in _VALID_DISPUTE_STATUSES:
            raise HTTPException(status_code=400, detail="Invalid dispute_status (must be none, contested, upheld, dismissed, or waived)")
        normalized_dispute = "" if dstat == "none" else dstat
    with pool.connection() as conn, conn.transaction():
        lock_utility_accounts(conn, [body.account_number], bill_id=bill_id)
        existing = conn.execute(
            "SELECT bill_type, payment_status, amount_due, amount_paid, account_number "
            "FROM municipal_bills WHERE id = %s FOR UPDATE",
            (bill_id,),
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Bill not found")
        require_bill_type_permission(user, existing["bill_type"])
        if body.bill_type is not None and body.bill_type != existing["bill_type"]:
            require_bill_type_permission(user, body.bill_type)
        cur_status = (existing["payment_status"] or "").strip().lower()
        if cur_status in _TERMINAL_BILL_STATUSES and any(
            v is not None
            for v in (body.amount_due, body.amount_paid, body.payment_status, body.line_items, body.bill_type)
        ):
            raise HTTPException(
                status_code=409,
                detail=f"Cannot modify financial or payment status fields on a {cur_status} bill",
            )
        # Money only changes together with a ledger entry, so it can be refunded or voided later.
        prev_paid = parse_fee_cents(existing["amount_paid"])
        new_paid = prev_paid if clean_paid_amt is None else parse_fee_cents(clean_paid_amt)
        if body.payment_status == "paid":
            new_paid = max(new_paid, parse_fee_cents(existing["amount_due"] if clean_due_amt is None else clean_due_amt))
        if new_paid != prev_paid:
            clean_paid_amt = f"${new_paid / 100:.2f}"
        sets: list[sql.Composable] = [sql.SQL("updated_at = now()")]
        params: list = []
        for field in (
            "bill_type", "account_number", "payer_name", "payer_email",
            "service_address", "description", "due_date",
            "payment_method", "payment_ref", "notes",
            "dispute_notes", "gl_account_code",
        ):
            val = getattr(body, field)
            if val is not None:
                sets.append(sql.SQL("{} = %s").format(sql.Identifier(field)))
                params.append(val.strip())
        if clean_due_amt is not None:
            sets.append(sql.SQL("amount_due = %s"))
            params.append(clean_due_amt)
        if clean_paid_amt is not None:
            sets.append(sql.SQL("amount_paid = %s"))
            params.append(clean_paid_amt)
        if normalized_dispute is not None:
            sets.append(sql.SQL("dispute_status = %s"))
            params.append(normalized_dispute)
        if body.line_items is not None:
            sets.append(sql.SQL("line_items = %s::jsonb"))
            params.append(json.dumps([li.model_dump() for li in body.line_items]))
        if body.payment_status is not None:
            sets.append(sql.SQL("payment_status = %s"))
            params.append(body.payment_status)
            if body.payment_status == "paid":
                sets.append(sql.SQL("paid_at = COALESCE(paid_at, now())"))
            elif body.payment_status == "unpaid":
                sets.append(sql.SQL("paid_at = NULL"))
        params.append(bill_id)
        row = conn.execute(
            sql.SQL("UPDATE municipal_bills SET {} WHERE id = %s RETURNING {}").format(
                sql.SQL(", ").join(sets), sql.SQL(_BILL_COLS)
            ),
            tuple(params),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Bill not found")
        if new_paid != prev_paid:
            conn.execute(
                "INSERT INTO bill_transactions (bill_id, kind, amount_cents, payment_method, payment_ref, reason, recorded_by) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (
                    bill_id,
                    "payment" if new_paid > prev_paid else "refund",
                    abs(new_paid - prev_paid),
                    row["payment_method"],
                    row["payment_ref"],
                    "Marked paid" if body.payment_status == "paid" else "Amount paid corrected",
                    user["username"],
                ),
            )
        accounts = {(existing["account_number"] or "").strip().upper()} if existing["bill_type"] == "utility" else set()
        if row["bill_type"] == "utility":
            accounts.add((row["account_number"] or "").strip().upper())
        for acct in sorted(accounts - {""}):
            sync_utility_account_balance(conn, acct)
    record_audit(user["username"], "bill.updated", "municipal_bills", bill_id, f"Updated bill {row['reference_number']}")
    return row_to_bill(row, include_private=True)


@router.delete("/bills/{bill_id}", response_model=DeletedOut, response_model_exclude_unset=True)
def delete_bill(bill_id: int, user: dict = Depends(require_billing_staff)):
    require_not_demo_mode("Deleting bills")
    with pool.connection() as conn, conn.transaction():
        lock_utility_accounts(conn, bill_id=bill_id)
        existing = conn.execute(
            "SELECT reference_number, bill_type, account_number, payment_status, amount_paid, "
            "EXISTS (SELECT 1 FROM bill_transactions t WHERE t.bill_id = municipal_bills.id) AS has_transactions "
            "FROM municipal_bills WHERE id = %s FOR UPDATE",
            (bill_id,),
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Bill not found")
        require_bill_type_permission(user, existing["bill_type"])
        if (existing["payment_status"] or "").lower() in _TERMINAL_BILL_STATUSES:
            raise HTTPException(status_code=409, detail="Cannot delete a paid, rolled-over, or tax-certified bill")
        if (existing["payment_status"] or "").lower() != "unpaid" or existing["has_transactions"] or parse_fee_cents(existing["amount_paid"]) > 0:
            raise HTTPException(
                status_code=409,
                detail="This bill has payment history that must be kept. Waive it, or refund it and cancel the debt, instead of deleting it.",
            )
        conn.execute("DELETE FROM municipal_bills WHERE id = %s", (bill_id,))
        if existing["bill_type"] == "utility" and existing["account_number"]:
            sync_utility_account_balance(conn, existing["account_number"])
    record_audit(user["username"], "bill.deleted", "municipal_bills", bill_id, f"Deleted bill {existing['reference_number']}")
    return {"deleted": True}


def upsert_citation_bill(
    conn,
    *,
    complaint_number: str,
    property_address: str,
    ordinance_section: str,
    amount_due: str,
    due_date: str = "",
    actor_username: str = "system",
) -> None:
    """Auto-create a payable citation bill, or update it when the assessed fine has changed.

    Saving a complaint resends its fine. An unchanged fine must leave the bill alone, or late
    fees and hearing adjustments made on the bill would be lost.
    """
    fine_cents = parse_fee_cents(amount_due)
    if fine_cents <= 0:
        return
    amount_due = f"${fine_cents / 100:.2f}"
    try:
        due_date = normalize_date(due_date)
    except ValueError:
        due_date = ""
    desc = f"Code Enforcement Citation ({ordinance_section})" if ordinance_section else f"Code Enforcement Citation ({complaint_number})"
    line_items = [{"label": desc, "amount": amount_due}]
    existing = conn.execute(
        "SELECT id, payment_status, amount_due, line_items, statement_meta FROM municipal_bills "
        "WHERE bill_type = 'citation' AND account_number = %s ORDER BY id DESC LIMIT 1 FOR UPDATE",
        (complaint_number,),
    ).fetchone()
    if existing:
        items = existing["line_items"] if isinstance(existing["line_items"], list) else []
        meta = existing["statement_meta"] if isinstance(existing["statement_meta"], dict) else {}
        billed_fine = meta.get("citation_fine_cents")
        if billed_fine is None:
            billed_fine = parse_fee_cents(items[0].get("amount") if items else existing["amount_due"])
        if int(billed_fine) == fine_cents or existing["payment_status"] != "unpaid":
            return
        line_items += items[1:]
        conn.execute(
            "UPDATE municipal_bills SET amount_due = %s, "
            "due_date = COALESCE(NULLIF(%s, ''), due_date), "
            "service_address = %s, description = %s, line_items = %s::jsonb, "
            "statement_meta = statement_meta || jsonb_build_object('citation_fine_cents', %s::int), updated_at = now() "
            "WHERE id = %s",
            (
                f"${sum(parse_fee_cents(it.get('amount')) for it in line_items) / 100:.2f}",
                due_date, property_address or "", desc, json.dumps(line_items), fine_cents, existing["id"],
            ),
        )
        return
    ref = f"CIT-{complaint_number.strip().upper()}-{secrets.token_hex(4).upper()}"
    conn.execute(
        "INSERT INTO municipal_bills "
        "(reference_number, bill_type, account_number, service_address, description, amount_due, due_date, created_by, line_items, statement_meta) "
        "VALUES (%s, 'citation', %s, %s, %s, %s, %s, %s, %s::jsonb, jsonb_build_object('citation_fine_cents', %s::int))",
        (ref, complaint_number, property_address or "", desc, amount_due, due_date, actor_username, json.dumps(line_items), fine_cents),
    )


class RecordPaymentIn(BaseModel):
    payment_amount: str = Field(..., max_length=32)
    payment_method: str = Field(default="check", max_length=64)
    payment_ref: str = Field(default="", max_length=128)
    allow_overpayment: bool = False


@payment_router.get("/bills/{bill_id}/transactions")
def list_bill_transactions(bill_id: int, user: dict = Depends(require_billing_staff)):
    with pool.connection() as conn:
        brow = conn.execute("SELECT bill_type FROM municipal_bills WHERE id = %s", (bill_id,)).fetchone()
        if not brow:
            raise HTTPException(status_code=404, detail="Bill not found")
        require_bill_type_permission(user, brow[0])
        rows = conn.execute(
            "SELECT id, kind, amount_cents, payment_method, payment_ref, reason, recorded_by, created_at "
            "FROM bill_transactions WHERE bill_id = %s ORDER BY id DESC",
            (bill_id,),
        ).fetchall()
    return [
        {
            "id": r["id"],
            "kind": r["kind"],
            "amount": f"${r['amount_cents'] / 100:.2f}",
            "amount_cents": r["amount_cents"],
            "payment_method": r["payment_method"],
            "payment_ref": r["payment_ref"],
            "reason": r["reason"],
            "recorded_by": r["recorded_by"],
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        }
        for r in rows
    ]


def open_status(due_cents: int, paid_cents: int) -> str:
    """Status of a bill that is not waived, cancelled, rolled over or certified."""
    if due_cents > 0 and paid_cents >= due_cents:
        return "paid"
    return "partial" if paid_cents > 0 else "unpaid"


def apply_bill_payment(
    conn,
    bill_id: int,
    pay_cents: int,
    method: str,
    payment_ref: str,
    actor_username: str,
    *,
    notes: str = "",
    allow_overpayment: bool = False,
):
    """Record a bill payment with partial-payment status, ledger transaction, utility sync, and audit."""
    lock_utility_accounts(conn, bill_id=bill_id)
    r = conn.execute(
        sql.SQL("SELECT {} FROM municipal_bills WHERE id = %s FOR UPDATE").format(sql.SQL(_BILL_COLS)),
        (bill_id,),
    ).fetchone()
    if not r:
        return None
    cur_status = (r["payment_status"] or "").strip().lower()
    if cur_status in ("paid", "waived", "refunded", "rolled_over", "certified_to_tax"):
        raise HTTPException(status_code=409, detail=f"Cannot record payment on a {cur_status} bill")
    due_cents = parse_fee_cents(r["amount_due"])
    prev_paid = parse_fee_cents(r["amount_paid"])
    remaining = max(0, due_cents - prev_paid)
    if due_cents > 0 and pay_cents > remaining and not allow_overpayment:
        raise HTTPException(
            status_code=409,
            detail=(
                f"A payment of ${pay_cents / 100:.2f} is more than the ${remaining / 100:.2f} still owed on this bill. "
                "Confirm the overpayment to record it."
            ),
        )
    new_paid = prev_paid + pay_cents
    next_status = "paid" if (due_cents > 0 and new_paid >= due_cents) else "partial"
    row = conn.execute(
        sql.SQL(
            "UPDATE municipal_bills SET "
            "amount_paid = %s, payment_method = %s, payment_ref = %s, "
            "payment_status = %s, "
            "paid_at = CASE WHEN %s = 'paid' THEN COALESCE(paid_at, now()) ELSE paid_at END, "
            "notes = COALESCE(NULLIF(%s, ''), notes), "
            "updated_at = now() WHERE id = %s RETURNING {}"
        ).format(sql.SQL(_BILL_COLS)),
        (
            f"${new_paid / 100:.2f}",
            method,
            payment_ref,
            next_status,
            next_status,
            notes,
            bill_id,
        ),
    ).fetchone()
    conn.execute(
        "INSERT INTO bill_transactions (bill_id, kind, amount_cents, payment_method, payment_ref, recorded_by) "
        "VALUES (%s, 'payment', %s, %s, %s, %s)",
        (bill_id, pay_cents, method, payment_ref, actor_username),
    )
    if row["bill_type"] == "utility" and row["account_number"]:
        sync_utility_account_balance(conn, row["account_number"])
    record_audit(actor_username, "bill.payment_recorded", "municipal_bills", str(bill_id), f"{row['reference_number']}: +${pay_cents / 100:.2f} via {method}", conn=conn)
    return row


@payment_router.post("/bills/{bill_id}/record-payment")
def record_partial_or_full_payment(
    bill_id: int,
    body: RecordPaymentIn,
    user: dict = Depends(require_billing_staff),
):
    # audit-exempt: _apply_bill_payment calls record_audit()
    clean_pay = validate_bill_amount(body.payment_amount, field_name="payment_amount", allow_zero=False)
    pay_cents = parse_fee_cents(clean_pay)
    method = body.payment_method.strip() or "check"
    ref = body.payment_ref.strip()
    with pool.connection() as conn, conn.transaction():
        brow = conn.execute("SELECT bill_type FROM municipal_bills WHERE id = %s", (bill_id,)).fetchone()
        if not brow:
            raise HTTPException(status_code=404, detail="Bill not found")
        require_bill_type_permission(user, brow[0])
        row = apply_bill_payment(
            conn, bill_id, pay_cents, method, ref, user["username"], allow_overpayment=body.allow_overpayment
        )
        if not row:
            raise HTTPException(status_code=404, detail="Bill not found")
    return row_to_bill(row, include_private=True)


class ContestCitationIn(BaseModel):
    reference_number: str = Field(..., max_length=64)
    verify: str = Field(default="", max_length=64)
    reason: str = Field(default="", max_length=2000)


@contest_router.post("/public/bills/contest", dependencies=[Depends(require_public_card_enabled("citations"))])
def contest_public_citation(body: ContestCitationIn, request: Request):
    ref = body.reference_number.strip().upper()
    reason = body.reason.strip()
    if not ref or not reason:
        raise HTTPException(status_code=400, detail="Reference number and reason are required")
    with pool.connection() as conn, conn.transaction():
        load_verified_public_bill(conn, ref, body.verify, request)
        row = conn.execute(
            sql.SQL(
                "UPDATE municipal_bills SET dispute_status = 'contested', dispute_notes = %s, updated_at = now() "
                "WHERE UPPER(reference_number) = %s AND bill_type = 'citation' AND payment_status = 'unpaid' "
                "  AND COALESCE(dispute_status, '') = '' "
                "RETURNING {}"
            ).format(sql.SQL(_BILL_COLS)),
            (reason, ref),
        ).fetchone()
        if not row:
            already = conn.execute(
                "SELECT 1 FROM municipal_bills "
                "WHERE UPPER(reference_number) = %s AND bill_type = 'citation' AND COALESCE(dispute_status, '') <> ''",
                (ref,),
            ).fetchone()
            if already:
                raise HTTPException(status_code=409, detail="Citation has already been contested")
            raise HTTPException(status_code=404, detail="Unpaid citation not found")
        mail.send_notification_email(
            "citations_contested",
            f"[DocketHall] Citation Contested: {ref}",
            f"Citation {ref} was contested online.\nReason: {reason}",
            link_path="/app#citations-manage",
            request=request,
            conn=conn,
        )
    return row_to_bill(row, include_private=False)
