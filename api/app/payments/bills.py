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

"""Configurable Native Online Payments via Stripe Checkout REST API."""
from decimal import Decimal, ROUND_HALF_UP
from itertools import islice
import hmac
import json
import re
import secrets
from typing import Annotated, Literal
from urllib.parse import quote
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from psycopg import sql
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..audit import record_audit
from ..auth import current_user, has_permission, is_demo_mode, require_not_demo_mode, require_permission
from ..blog_utils import validate_optional_email
from ..csv_utils import safe_csv_writer
from ..db import pool
from ..rate_limit import LoginAttemptTracker, get_client_ip, is_rate_limiting_enabled
from ..registry import is_feature_enabled, is_module_enabled, is_public_card_enabled, require_public_card_enabled


from ..civic_time import city_today
from ..money import parse_fee_cents
from .schema import _load_stripe_row, normalize_date

router = APIRouter()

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

    @field_validator("payer_email")
    @classmethod
    def _validate_payer_email(cls, v: str) -> str:
        return validate_optional_email(v)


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

    @field_validator("payer_email")
    @classmethod
    def _validate_payer_email(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return validate_optional_email(v)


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


def _row_to_bill(r, include_private: bool = True) -> dict:
    raw_meta = r[24] if len(r) > 24 and isinstance(r[24], dict) else {}
    stmt_meta = (
        raw_meta
        if include_private
        else {k: v for k, v in raw_meta.items() if str(k).lower() in _PUBLIC_SAFE_META_KEYS}
    )
    out = {
        "id": r[0],
        "reference_number": r[1],
        "bill_type": r[2],
        "account_number": r[3],
        "service_address": r[6],
        "description": r[7],
        "amount_due": r[8],
        "due_date": r[9],
        "payment_status": r[10],
        "paid_at": r[11].isoformat() if r[11] else None,
        "created_at": r[16].isoformat() if r[16] else None,
        "line_items": r[18] if len(r) > 18 and isinstance(r[18], list) else [],
        "amount_paid": (r[19] or "") if len(r) > 19 else "",
        "late_fee_applied": bool(r[20]) if len(r) > 20 else False,
        "dispute_status": (r[21] or "") if len(r) > 21 else "",
        "gl_account_code": (r[23] or "") if len(r) > 23 else "",
        "statement_meta": stmt_meta,
    }
    if include_private:
        out.update({
            "payer_name": r[4],
            "payer_email": r[5],
            "payment_method": r[12],
            "payment_ref": r[13],
            "mail_provider": (r[25] or "") if len(r) > 25 else "",
            "mail_job_id": (r[26] or "") if len(r) > 26 else "",
            "mail_status": (r[27] or "") if len(r) > 27 else "",
            "mailed_at": r[28].isoformat() if len(r) > 28 and r[28] else None,
            "notes": r[14],
            "created_by": r[15],
            "updated_at": r[17].isoformat() if r[17] else None,
            "dispute_notes": (r[22] or "") if len(r) > 22 else "",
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
    due = parse_fee_cents(row[8])
    items = row[18] if len(row) > 18 and isinstance(row[18], list) else []
    late = sum(parse_fee_cents(i.get("amount")) for i in items if isinstance(i, dict) and i.get("label") == "Past-Due Late Fee")
    paid = parse_fee_cents(row[19] if len(row) > 19 else "")
    return {c for c in (due, due - late, due - paid) if c > 0}


def _matches_bill_amount(row, verify: str) -> bool:
    v = (verify or "").strip()
    return bool(_BILL_AMOUNT_RE.match(v)) and parse_fee_cents(v) in _bill_amounts_cents(row)


def _account_is_in_reference(row) -> bool:
    """A citation's reference may be built from its complaint number, which then proves nothing more."""
    account = (row[3] or "").strip().upper()
    return bool(row[2] == "citation" and account and account in (row[1] or "").upper())


def _matches_bill_verify(row, verify: str) -> bool:
    """Verify the second detail given with a reference number.

    Accepts the account number, street number, customer's last name (or business name), or billed
    amount. A ZIP code proves too little: most customers in a small city share one. Fines are often a
    standard amount, so a citation's amount counts only when the citation has no other detail on file.
    """
    v = _clean_proof(verify)
    if not v:
        return False
    account = "" if _account_is_in_reference(row) else _clean_proof(row[3])
    if account and hmac.compare_digest(v.encode(), account.encode()):
        return True
    street = _STREET_NUMBER_RE.match((row[6] or "").strip().lower())
    if street and v == street.group(1):
        return True
    if len(v) > 1 and _matches_last_name(row[4] or "", v):
        return True
    has_other_detail = bool(account or street or (row[4] or "").strip())
    return (row[2] == "utility" or not has_other_detail) and _matches_bill_amount(row, verify)


# An account lookup may be verified with the amount of one of this many newest bills.
_RECENT_BILLS_FOR_PROOF = 3


def _matches_account_verify(rows, verify: str) -> bool:
    """Verify an account lookup with something printed on one of its bills: a reference number or recent amount."""
    v = (verify or "").strip().upper()
    if not v:
        return False
    if any(hmac.compare_digest(v.encode(), str(r[1] or "").strip().upper().encode()) for r in rows):
        return True
    newest = sorted((r for r in rows if r[2] == "utility"), key=lambda r: r[0], reverse=True)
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
    return bool(email and (user or {}).get("email_verified") and email == (row[5] or "").strip().lower())


def _pay_link(reference_number: str) -> str:
    """Pay Bills page with the reference filled in; the customer adds the second detail."""
    return f"/pay?ref={quote(reference_number, safe='')}"


def _lookup_hint(bill_type: str, reference_number: str) -> str:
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


@router.get("/bills/public-lookup")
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
        _row_to_bill(r, include_private=False)
        for r in rows
        if (r[2] == "utility" and allow_util) or (r[2] == "citation" and allow_cit)
    ]


def _require_billing_staff(user: dict = Depends(require_permission("settings.manage", "utilities.manage", "citations.manage", "licensing.manage"))) -> dict:
    return user


_ALL_BILL_TYPES = frozenset({"utility", "citation", "license", "misc"})
_TERMINAL_BILL_STATUSES = frozenset({"paid", "certified_to_tax", "rolled_over"})
_VALID_DISPUTE_STATUSES = frozenset({"", "none", "contested", "upheld", "dismissed", "waived"})


def _allowed_bill_types(user: dict) -> set[str]:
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


def _parse_bill_types(raw: str) -> list[str]:
    """Bill types from a query value such as "license" or "license,misc"."""
    return sorted({t.strip().lower() for t in (raw or "").split(",") if t.strip()})


def _require_bill_type_permission(user: dict, bill_type: str) -> None:
    btype = (bill_type or "").strip().lower()
    if btype not in _allowed_bill_types(user):
        raise HTTPException(status_code=403, detail=f"Insufficient permissions for {btype or 'this'} billing")


@router.get("/bills")
def list_bills(
    bill_type: str = "",
    payment_status: str = "",
    q: str = "",
    dispute_status: Literal["", "contested", "resolved", "any"] = "",
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
    offset: Annotated[int, Query(ge=0)] = 0,
    user: dict = Depends(_require_billing_staff),
):
    allowed = _allowed_bill_types(user)
    if not allowed:
        return []
    clauses = [sql.SQL("bill_type = ANY(%s)")]
    params: list = [sorted(allowed)]
    req_types = _parse_bill_types(bill_type)
    if req_types:
        for req_type in req_types:
            _require_bill_type_permission(user, req_type)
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
            (*params, limit, offset),
        ).fetchall()
    return [_row_to_bill(r, include_private=True) for r in rows]


@router.post("/bills", status_code=201)
def create_bill(body: BillIn, user: dict = Depends(_require_billing_staff)):
    _require_bill_type_permission(user, body.bill_type)
    clean_amount_due = _validate_bill_amount(body.amount_due, field_name="amount_due", allow_zero=False)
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
                # Carry the charge into the next cycle. Added rather than recomputed so that an
                # opening balance that has no bill behind it is kept.
                conn.execute(
                    "UPDATE utility_accounts SET previous_balance = previous_balance + %s, updated_at = now() "
                    "WHERE UPPER(account_number) = UPPER(%s)",
                    (Decimal(parse_fee_cents(clean_amount_due)) / 100, body.account_number.strip()),
                )
    except UniqueViolation:
        raise HTTPException(status_code=409, detail=f"Reference number '{ref}' already exists") from None
    record_audit(user["username"], "bill.created", "municipal_bills", row[0], f"Created {body.bill_type} bill {ref}")
    return _row_to_bill(row, include_private=True)


def _validate_optional_iso_date(raw: str | None, field_name: str = "due_date") -> str:
    from datetime import date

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


def _validate_bill_amount(raw: str, *, field_name: str, allow_zero: bool = False) -> str:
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


@router.patch("/bills/{bill_id}")
def update_bill(  # noqa: C901, PLR0912, PLR0915
    bill_id: int,
    body: BillPatchIn,
    user: dict = Depends(_require_billing_staff),
):
    clean_due_amt = _validate_bill_amount(body.amount_due, field_name="amount_due", allow_zero=False) if body.amount_due is not None else None
    clean_paid_amt = _validate_bill_amount(body.amount_paid, field_name="amount_paid", allow_zero=True) if body.amount_paid is not None else None
    if body.due_date is not None:
        _validate_optional_iso_date(body.due_date, "due_date")
    normalized_dispute: str | None = None
    if body.dispute_status is not None:
        dstat = body.dispute_status.strip().lower()
        if dstat not in _VALID_DISPUTE_STATUSES:
            raise HTTPException(status_code=400, detail="Invalid dispute_status (must be none, contested, upheld, dismissed, or waived)")
        normalized_dispute = "" if dstat == "none" else dstat
    with pool.connection() as conn, conn.transaction():
        from ..utilities import lock_utility_accounts
        lock_utility_accounts(conn, [body.account_number], bill_id=bill_id)
        existing = conn.execute(
            "SELECT bill_type, payment_status, amount_due, amount_paid, account_number "
            "FROM municipal_bills WHERE id = %s FOR UPDATE",
            (bill_id,),
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Bill not found")
        _require_bill_type_permission(user, existing[0])
        if body.bill_type is not None and body.bill_type != existing[0]:
            _require_bill_type_permission(user, body.bill_type)
        cur_status = (existing[1] or "").strip().lower()
        if cur_status in _TERMINAL_BILL_STATUSES and any(
            v is not None
            for v in (body.amount_due, body.amount_paid, body.payment_status, body.line_items, body.bill_type)
        ):
            raise HTTPException(
                status_code=409,
                detail=f"Cannot modify financial or payment status fields on a {cur_status} bill",
            )
        # Money only changes together with a ledger entry, so it can be refunded or voided later.
        prev_paid = parse_fee_cents(existing[3])
        new_paid = prev_paid if clean_paid_amt is None else parse_fee_cents(clean_paid_amt)
        if body.payment_status == "paid":
            new_paid = max(new_paid, parse_fee_cents(existing[2] if clean_due_amt is None else clean_due_amt))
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
                    row[12],
                    row[13],
                    "Marked paid" if body.payment_status == "paid" else "Amount paid corrected",
                    user["username"],
                ),
            )
        accounts = {(existing[4] or "").strip().upper()} if existing[0] == "utility" else set()
        if row[2] == "utility":
            accounts.add((row[3] or "").strip().upper())
        for acct in sorted(accounts - {""}):
            from ..utilities import sync_utility_account_balance
            sync_utility_account_balance(conn, acct)
    record_audit(user["username"], "bill.updated", "municipal_bills", bill_id, f"Updated bill {row[1]}")
    return _row_to_bill(row, include_private=True)


@router.delete("/bills/{bill_id}")
def delete_bill(bill_id: int, user: dict = Depends(_require_billing_staff)):
    require_not_demo_mode("Deleting bills")
    with pool.connection() as conn, conn.transaction():
        from ..utilities import lock_utility_accounts
        lock_utility_accounts(conn, bill_id=bill_id)
        existing = conn.execute(
            "SELECT reference_number, bill_type, account_number, payment_status, amount_paid, "
            "EXISTS (SELECT 1 FROM bill_transactions t WHERE t.bill_id = municipal_bills.id) "
            "FROM municipal_bills WHERE id = %s FOR UPDATE",
            (bill_id,),
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Bill not found")
        _require_bill_type_permission(user, existing[1])
        if (existing[3] or "").lower() in _TERMINAL_BILL_STATUSES:
            raise HTTPException(status_code=409, detail="Cannot delete a paid, rolled-over, or tax-certified bill")
        if (existing[3] or "").lower() != "unpaid" or existing[5] or parse_fee_cents(existing[4]) > 0:
            raise HTTPException(
                status_code=409,
                detail="This bill has payment history that must be kept. Waive it, or refund it and cancel the debt, instead of deleting it.",
            )
        conn.execute("DELETE FROM municipal_bills WHERE id = %s", (bill_id,))
        if existing[1] == "utility" and existing[2]:
            from ..utilities import sync_utility_account_balance
            sync_utility_account_balance(conn, existing[2])
    record_audit(user["username"], "bill.deleted", "municipal_bills", bill_id, f"Deleted bill {existing[0]}")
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
        items = existing[3] if isinstance(existing[3], list) else []
        meta = existing[4] if isinstance(existing[4], dict) else {}
        billed_fine = meta.get("citation_fine_cents")
        if billed_fine is None:
            billed_fine = parse_fee_cents(items[0].get("amount") if items else existing[2])
        if int(billed_fine) == fine_cents or existing[1] != "unpaid":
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
                due_date, property_address or "", desc, json.dumps(line_items), fine_cents, existing[0],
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


@router.get("/bills/import-template.csv")
def download_bills_csv_template(_: dict = Depends(_require_billing_staff)):
    import io
    from fastapi.responses import Response
    buf = io.StringIO()
    w = safe_csv_writer(buf)
    w.writerow(["reference_number", "bill_type", "account_number", "payer_name", "payer_email", "service_address", "description", "amount_due", "due_date"])
    w.writerow(["UTIL-7K3QX9M2", "utility", "ACCT-1001", "Jane Resident", "jane@example.com", "101 Main St", "November Water & Sewer", "78.50", "2026-12-15"])
    w.writerow(["CIT-W4H8RT6P", "citation", "", "John Driver", "", "200 Oak Ave", "Overnight Street Parking", "35.00", "2026-12-01"])
    return Response(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="dockethall-bills-import-template.csv"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


MAX_BILLS_CSV_BYTES = 5 * 1024 * 1024
MAX_BILLS_CSV_ROWS = 5000
MAX_BILLS_CSV_EMAILS = 200


@router.post("/bills/import-csv")
async def import_bills_csv(  # noqa: C901, PLR0915
    request: Request,
    file: UploadFile = File(...),
    send_emails: bool = Form(False),
    user: dict = Depends(_require_billing_staff),
):
    require_not_demo_mode("Importing bills CSV")
    import csv
    import io
    from ..integrations import send_direct_email

    raw = await file.read(MAX_BILLS_CSV_BYTES + 1)
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded CSV file is empty")
    if len(raw) > MAX_BILLS_CSV_BYTES:
        raise HTTPException(status_code=413, detail="CSV file exceeds 5 MB limit")

    def _run_import() -> dict:  # noqa: C901, PLR0912, PLR0915
        text = raw.decode("utf-8-sig", errors="replace")
        reader = csv.DictReader(io.StringIO(text))
        created = 0
        updated = 0
        skipped = 0
        emailed = 0
        processed_rows = 0
        errors: list[dict] = []

        def reject(ref_text: str, reason: str) -> None:
            errors.append({"row": processed_rows + 1, "reference_number": ref_text, "error": reason})

        affected_utility_accounts: set[str] = set()
        pending_emails: list[tuple[str, str, str, str]] = []
        with pool.connection() as conn, conn.transaction():
            from ..utilities import lock_utility_accounts
            listed = list(islice(csv.DictReader(io.StringIO(text)), MAX_BILLS_CSV_ROWS))
            current = conn.execute(
                "SELECT account_number FROM municipal_bills WHERE bill_type = 'utility' AND reference_number = ANY(%s)",
                ([(r.get("reference_number") or "").strip().upper() for r in listed],),
            ).fetchall()
            lock_utility_accounts(conn, [r.get("account_number") for r in listed] + [r[0] for r in current])
            for row in reader:
                processed_rows += 1
                if processed_rows > MAX_BILLS_CSV_ROWS:
                    raise HTTPException(status_code=400, detail=f"CSV import exceeds maximum of {MAX_BILLS_CSV_ROWS} rows")
                btype = (row.get("bill_type") or "utility").strip().lower()
                if btype not in ("utility", "citation", "license", "misc"):
                    btype = "utility"
                _require_bill_type_permission(user, btype)
                if btype == "utility" and not is_feature_enabled("utilities", "csv_import"):
                    raise HTTPException(status_code=404, detail="Utility CSV import is turned off")
                ref = (row.get("reference_number") or "").strip().upper()
                row_label = ref or (row.get("account_number") or row.get("payer_name") or "").strip()
                try:
                    amt = _validate_bill_amount(row.get("amount_due") or "", field_name="amount_due", allow_zero=False)
                except HTTPException as exc:
                    skipped += 1
                    reject(row_label, str(exc.detail))
                    continue
                acct = (row.get("account_number") or "").strip()
                pname = (row.get("payer_name") or "").strip()
                try:
                    pemail = validate_optional_email(row.get("payer_email") or "")
                except ValueError:
                    skipped += 1
                    reject(row_label, "Invalid payer_email")
                    continue
                addr = (row.get("service_address") or "").strip()
                desc = (row.get("description") or "").strip()
                try:
                    due = normalize_date(row.get("due_date") or "")
                except ValueError:
                    skipped += 1
                    reject(row_label, "Invalid due_date; expected YYYY-MM-DD or MM/DD/YYYY")
                    continue
                if not ref:
                    tmp_ref = f"{btype[:4].upper()}-TMP-{uuid.uuid4().hex[:8].upper()}"
                    inserted = conn.execute(
                        "INSERT INTO municipal_bills "
                        "(reference_number, bill_type, account_number, payer_name, payer_email, "
                        " service_address, description, amount_due, due_date, created_by) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
                        (tmp_ref, btype, acct, pname, pemail, addr, desc, amt, due, user["username"]),
                    ).fetchone()
                    ref = f"{btype[:4].upper()}-{inserted[0]:05d}-{secrets.token_hex(4).upper()}"
                    conn.execute(
                        "UPDATE municipal_bills SET reference_number = %s WHERE id = %s",
                        (ref, inserted[0]),
                    )
                    created += 1
                    if btype == "utility" and acct:
                        affected_utility_accounts.add(acct)
                else:
                    exists = conn.execute(
                        "SELECT id, bill_type, payment_status, account_number "
                        "FROM municipal_bills WHERE reference_number = %s",
                        (ref,),
                    ).fetchone()
                    if exists:
                        _require_bill_type_permission(user, exists[1])
                        if (exists[2] or "").strip().lower() in _TERMINAL_BILL_STATUSES:
                            skipped += 1
                            reject(row_label, f"Bill is already {exists[2]} and was not changed")
                            continue
                    upserted = conn.execute(
                        "INSERT INTO municipal_bills "
                        "(reference_number, bill_type, account_number, payer_name, payer_email, "
                        " service_address, description, amount_due, due_date, created_by) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                        "ON CONFLICT (reference_number) DO UPDATE SET "
                        "bill_type = EXCLUDED.bill_type, account_number = EXCLUDED.account_number, "
                        "payer_name = EXCLUDED.payer_name, payer_email = EXCLUDED.payer_email, "
                        "service_address = EXCLUDED.service_address, description = EXCLUDED.description, "
                        "amount_due = CASE WHEN municipal_bills.payment_status = 'unpaid' THEN EXCLUDED.amount_due ELSE municipal_bills.amount_due END, "
                        "due_date = EXCLUDED.due_date, updated_at = now() "
                        "WHERE municipal_bills.payment_status NOT IN ('paid', 'certified_to_tax', 'rolled_over') "
                        "RETURNING id",
                        (ref, btype, acct, pname, pemail, addr, desc, amt, due, user["username"]),
                    ).fetchone()
                    if not upserted:
                        skipped += 1
                        reject(row_label, "Bill is already settled and was not changed")
                        continue
                    if exists:
                        updated += 1
                        if exists[1] == "utility" and exists[3]:
                            affected_utility_accounts.add(exists[3])
                    else:
                        created += 1
                    if btype == "utility" and acct:
                        affected_utility_accounts.add(acct)
                if send_emails and pemail and "@" in pemail and len(pending_emails) < MAX_BILLS_CSV_EMAILS:
                    pending_emails.append((
                        pemail,
                        f"[DocketHall] New {btype.title()} Statement — {ref}",
                        f"Hello {pname or 'Resident'},\n\nA municipal statement ({ref}) for {amt} has been issued ({desc or btype}). Due date: {due or 'Upon receipt'}.\n\n{_lookup_hint(btype, ref)}",
                        ref,
                    ))
            if affected_utility_accounts:
                from ..utilities import sync_utility_account_balance
                for util_acct in sorted(affected_utility_accounts):
                    sync_utility_account_balance(conn, util_acct)
            for recipient, subject, body_txt, ref_num in pending_emails:
                send_direct_email(
                    [recipient],
                    subject,
                    body_txt,
                    link_path=_pay_link(ref_num),
                    request=request,
                    conn=conn,
                )
                emailed += 1
        record_audit(user["username"], "bill.import_csv", "municipal_bills", "csv_import", f"created={created}, updated={updated}, skipped={skipped}, emailed={emailed}")
        return {"created": created, "updated": updated, "skipped": skipped, "emailed": emailed, "errors": errors}

    return await run_in_threadpool(_run_import)


class LateFeeIn(BaseModel):
    bill_type: BillType
    dry_run: bool = False
    flat_fee: str = Field(default="10.00", max_length=32)
    percent_fee: float = Field(default=0.0, ge=0.0, le=50.0, allow_inf_nan=False)
    send_emails: bool = False


def _apply_late_fees_impl(  # noqa: C901, PLR0912, PLR0915
    conn,
    flat_cents: int,
    pct: float,
    grace_days: int = 0,
    send_emails: bool = True,
    actor: str = "system",
    request: Request | None = None,  # noqa: ARG001
    allowed_bill_types: set[str] | frozenset[str] | None = None,
    deferred_emails: list[tuple[str, str, str]] | None = None,
    combine: bool = False,
    preview: dict | None = None,
) -> tuple[int, int]:
    """Charge one late fee per overdue bill: `flat_cents`, else `pct`, or both when `combine` is set.

    With `preview`, nothing is changed: it receives the number of bills, their fee total and emails.
    """
    from datetime import timedelta

    if allowed_bill_types is None:
        raise ValueError("allowed_bill_types must be explicitly provided")
    if send_emails and deferred_emails is None:
        raise ValueError("deferred_emails must be provided when send_emails=True")
    if not allowed_bill_types:
        return 0, 0
    cutoff_str = (city_today(conn) - timedelta(days=max(0, grace_days))).isoformat()
    if preview is not None:
        preview.update(applied=0, fee_total_cents=0, emails=0)
    applied = 0
    emailed = 0
    pending_emails: list[tuple[str, str, str, str, int, str]] = []
    overdue = sql.SQL(
        "FROM municipal_bills "
        "WHERE payment_status IN ('unpaid', 'partial') AND late_fee_applied = FALSE "
        "AND due_date ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$' AND due_date < %s AND bill_type = ANY(%s) "
        "AND dispute_status NOT IN ('contested', 'dismissed', 'waived') "
    )
    overdue_params = (cutoff_str, sorted(allowed_bill_types))
    with conn.transaction():
        if preview is None and "utility" in allowed_bill_types:
            from ..utilities import lock_utility_accounts
            accounts = conn.execute(
                sql.SQL("SELECT DISTINCT account_number {} AND bill_type = 'utility'").format(overdue), overdue_params
            ).fetchall()
            lock_utility_accounts(conn, [a[0] for a in accounts])
        rows = conn.execute(
            sql.SQL("SELECT {} {} FOR UPDATE SKIP LOCKED").format(sql.SQL(_BILL_COLS), overdue), overdue_params
        ).fetchall()
        for r in rows:
            cur_cents = parse_fee_cents(r[8])
            paid_cents = parse_fee_cents(r[19] if len(r) > 19 else "")
            remaining_cents = max(0, cur_cents - paid_cents)
            if remaining_cents <= 0:
                continue
            pct_cents = int((Decimal(remaining_cents) * Decimal(str(pct)) / 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
            fee_cents = flat_cents + pct_cents if combine else (flat_cents if flat_cents > 0 else pct_cents)
            if fee_cents <= 0:
                continue
            if preview is not None:
                preview["applied"] += 1
                preview["fee_total_cents"] += fee_cents
                preview["emails"] += int(bool(r[5] and "@" in r[5]))
                continue
            new_total_cents = cur_cents + fee_cents
            items = list(r[18]) if len(r) > 18 and isinstance(r[18], list) else [{"label": r[7] or "Principal Balance", "amount": f"${cur_cents / 100:.2f}"}]
            items.append({"label": "Past-Due Late Fee", "amount": f"${fee_cents / 100:.2f}"})
            new_amt = f"${new_total_cents / 100:.2f}"
            updated = conn.execute(
                "UPDATE municipal_bills SET amount_due = %s, line_items = %s::jsonb, late_fee_applied = TRUE, updated_at = now() "
                "WHERE id = %s AND late_fee_applied = FALSE AND payment_status IN ('unpaid', 'partial') RETURNING id",
                (new_amt, json.dumps(items), r[0]),
            ).fetchone()
            if not updated:
                continue
            if r[2] == "utility" and r[3]:
                from ..utilities import sync_utility_account_balance
                sync_utility_account_balance(conn, r[3])
            applied += 1
            if send_emails and r[5] and "@" in r[5]:
                pending_emails.append((r[5], r[1], r[4], r[9], fee_cents, new_amt))
    for recipient, ref_num, payer_name, orig_due, fee_cents, new_amt in pending_emails:
        subj = f"[DocketHall] Past-Due Notice & Late Fee — {ref_num}"
        body_txt = f"Hello {payer_name or 'Resident'},\n\nStatement {ref_num} (originally due {orig_due}) is past due. A late fee of ${fee_cents / 100:.2f} has been applied. New total due: {new_amt}."
        deferred_emails.append((recipient, subj, body_txt))  # type: ignore[union-attr]  # required above with send_emails
        emailed += 1
    if applied > 0:
        record_audit(actor, "bill.apply_late_fees", "municipal_bills", "late_fees", f"Applied late fees to {applied} overdue bill(s)", conn=conn)
    return applied, emailed


@router.post("/bills/apply-late-fees")
def apply_late_fees(
    body: LateFeeIn,
    request: Request,
    user: dict = Depends(_require_billing_staff),
):
    # audit-exempt: _apply_late_fees_impl calls record_audit()
    from ..integrations import send_direct_email

    _require_bill_type_permission(user, body.bill_type)
    if body.bill_type == "utility" and not is_feature_enabled("utilities", "late_fees"):
        raise HTTPException(status_code=404, detail="Utility late fees are turned off")
    if body.send_emails and not body.dry_run:
        require_not_demo_mode("Sending late fee emails")
    clean_flat = _validate_bill_amount(body.flat_fee, field_name="flat_fee", allow_zero=True)
    flat_cents = parse_fee_cents(clean_flat)
    pct = max(0.0, float(body.percent_fee or 0.0))
    deferred_emails: list[tuple[str, str, str]] = []
    preview: dict | None = {} if body.dry_run else None
    with pool.connection() as conn, conn.transaction():
        applied, emailed = _apply_late_fees_impl(
            conn,
            flat_cents,
            pct,
            grace_days=0,
            send_emails=body.send_emails,
            actor=user["username"],
            request=request,
            allowed_bill_types=_allowed_bill_types(user) & {body.bill_type},
            deferred_emails=deferred_emails,
            preview=preview,
        )
        for recipient, subj, body_txt in deferred_emails:
            send_direct_email([recipient], subj, body_txt, link_path="/#pay", request=request, conn=conn)
    if preview is not None:
        return {"dry_run": True, **preview}
    return {"applied": applied, "emailed": emailed}


class BillingAutomationIn(BaseModel):
    auto_late_fees_enabled: bool = False
    grace_days: int = Field(default=5, ge=0, le=90)
    flat_fee: str = Field(default="$15.00", max_length=32)
    percent_fee: float = Field(default=0.0, ge=0.0, le=50.0, allow_inf_nan=False)
    delinquency_notice_days: int = Field(default=15, ge=1, le=180)
    send_emails: bool = True


@router.get("/automation-settings")
def get_billing_automation_settings(_: dict = Depends(_require_billing_staff)):
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT auto_late_fees_enabled, grace_days, flat_fee, percent_fee, delinquency_notice_days, send_emails "
            "FROM billing_automation_settings WHERE id = 1"
        ).fetchone()
    if not row:
        return BillingAutomationIn().model_dump()
    return {
        "auto_late_fees_enabled": bool(row[0]),
        "grace_days": row[1],
        "flat_fee": row[2],
        "percent_fee": float(row[3] or 0.0),
        "delinquency_notice_days": row[4],
        "send_emails": bool(row[5]),
    }


@router.put("/automation-settings")
def update_billing_automation_settings(body: BillingAutomationIn, user: dict = Depends(require_permission("settings.manage"))):
    require_not_demo_mode("Updating billing automation settings")
    clean_flat = _validate_bill_amount(body.flat_fee, field_name="flat_fee", allow_zero=True) or "$0.00"
    with pool.connection() as conn:
        conn.execute(
            "INSERT INTO billing_automation_settings "
            "(id, auto_late_fees_enabled, grace_days, flat_fee, percent_fee, delinquency_notice_days, send_emails, updated_at) "
            "VALUES (1, %s, %s, %s, %s, %s, %s, now()) "
            "ON CONFLICT (id) DO UPDATE SET "
            "auto_late_fees_enabled = EXCLUDED.auto_late_fees_enabled, "
            "grace_days = EXCLUDED.grace_days, "
            "flat_fee = EXCLUDED.flat_fee, "
            "percent_fee = EXCLUDED.percent_fee, "
            "delinquency_notice_days = EXCLUDED.delinquency_notice_days, "
            "send_emails = EXCLUDED.send_emails, "
            "updated_at = now()",
            (
                body.auto_late_fees_enabled,
                body.grace_days,
                clean_flat,
                body.percent_fee,
                body.delinquency_notice_days,
                body.send_emails,
            ),
        )
    record_audit(user["username"], "billing.automation_updated", "billing_automation", "1", "Updated billing automation settings")
    return {**body.model_dump(), "flat_fee": clean_flat}


# An unpaid bill is reminded about at most this often, not on every daily run.
DELINQUENCY_NOTICE_REPEAT_DAYS = 30


def run_daily_late_fees_and_delinquency(request: Request | None = None) -> dict:  # noqa: C901
    """Apply configured automatic late fees and send delinquency notices for overdue bills."""
    from datetime import timedelta
    from ..integrations import send_direct_email

    if is_demo_mode():
        return {"enabled": False, "late_fees_applied": 0, "delinquency_notices": 0}
    enabled_bill_types: set[str] = set()
    if is_module_enabled("utilities") and is_feature_enabled("utilities", "late_fees"):
        enabled_bill_types.add("utility")
    if is_module_enabled("citations"):
        enabled_bill_types.add("citation")
    if is_module_enabled("licensing") or is_module_enabled("permits"):
        enabled_bill_types.update({"license", "misc"})
    if not enabled_bill_types:
        return {"enabled": False, "late_fees_applied": 0, "delinquency_notices": 0}

    deferred_late_fee_emails: list[tuple[str, str, str]] = []
    pending_delinq_emails: list[tuple[str, str, str, str, str]] = []
    with pool.connection() as conn, conn.transaction():
        cfg = conn.execute(
            "SELECT auto_late_fees_enabled, grace_days, flat_fee, percent_fee, delinquency_notice_days, send_emails "
            "FROM billing_automation_settings WHERE id = 1"
        ).fetchone()
        if not cfg or not cfg[0]:
            return {"enabled": False, "late_fees_applied": 0, "delinquency_notices": 0}
        clean_flat = _validate_bill_amount(str(cfg[2] or ""), field_name="flat_fee", allow_zero=True)
        flat_cents = parse_fee_cents(clean_flat)
        pct = float(cfg[3] or 0.0)
        grace_days = int(cfg[1] or 0)
        delinq_days = int(cfg[4] or 15)
        send_emails = bool(cfg[5])

        applied, emailed = _apply_late_fees_impl(
            conn,
            flat_cents,
            pct,
            grace_days=grace_days,
            send_emails=send_emails,
            actor="system",
            request=request,
            allowed_bill_types=enabled_bill_types,
            deferred_emails=deferred_late_fee_emails,
        )

        if send_emails:
            today = city_today(conn)
            today_str = today.isoformat()
            delinq_cutoff = (today - timedelta(days=max(1, delinq_days))).isoformat()
            repeat_cutoff = (today - timedelta(days=DELINQUENCY_NOTICE_REPEAT_DAYS)).isoformat()
            with conn.transaction():
                overdue = conn.execute(
                    sql.SQL(
                        "SELECT {} FROM municipal_bills "
                        "WHERE payment_status IN ('unpaid', 'partial') AND due_date ~ '^[0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}}$' AND due_date < %s "
                        "AND bill_type = ANY(%s) "
                        "AND dispute_status NOT IN ('contested', 'dismissed', 'waived') "
                        "AND COALESCE(statement_meta->>'last_delinquency_notice_date', '') <= %s "
                        "FOR UPDATE SKIP LOCKED"
                    ).format(sql.SQL(_BILL_COLS)),
                    (delinq_cutoff, sorted(enabled_bill_types), repeat_cutoff),
                ).fetchall()
                for r in overdue:
                    meta = dict(r[24]) if len(r) > 24 and isinstance(r[24], dict) else {}
                    if not (r[5] and "@" in r[5]):
                        continue
                    meta["last_delinquency_notice_date"] = today_str
                    claimed = conn.execute(
                        "UPDATE municipal_bills SET statement_meta = %s::jsonb, updated_at = now() "
                        "WHERE id = %s AND COALESCE(statement_meta->>'last_delinquency_notice_date', '') <= %s "
                        "RETURNING id",
                        (json.dumps(meta), r[0], repeat_cutoff),
                    ).fetchone()
                    if claimed:
                        pending_delinq_emails.append((r[5], r[1], r[4], r[9], r[8]))
        for recipient, subj, body_txt in deferred_late_fee_emails:
            send_direct_email([recipient], subj, body_txt, link_path="/#pay", request=request, conn=conn)
        delinq_sent = 0
        for recipient, ref_num, payer_name, orig_due, amt_due in pending_delinq_emails:
            send_direct_email(
                [recipient],
                f"[DocketHall] Delinquency Notice — {ref_num}",
                f"Hello {payer_name or 'Resident'},\n\nStatement {ref_num} (due {orig_due}) remains unpaid/partial. Current amount due: {amt_due}. Please remit payment promptly.",
                link_path=_pay_link(ref_num),
                request=request,
                conn=conn,
            )
            delinq_sent += 1
    return {"enabled": True, "late_fees_applied": applied, "late_fee_emails": emailed, "delinquency_notices": delinq_sent}


class RecordPaymentIn(BaseModel):
    payment_amount: str = Field(..., max_length=32)
    payment_method: str = Field(default="check", max_length=64)
    payment_ref: str = Field(default="", max_length=128)
    allow_overpayment: bool = False


class RefundIn(BaseModel):
    refund_amount: str = Field(..., max_length=32)
    refund_method: str = Field(default="check", max_length=64)
    refund_ref: str = Field(default="", max_length=128)
    reason: str = Field(default="", max_length=500)
    cancel_debt: bool = Field(default=False, description="Close the bill as refunded instead of reopening the debt")


@router.get("/bills/{bill_id}/transactions")
def list_bill_transactions(bill_id: int, user: dict = Depends(_require_billing_staff)):
    with pool.connection() as conn:
        brow = conn.execute("SELECT bill_type FROM municipal_bills WHERE id = %s", (bill_id,)).fetchone()
        if not brow:
            raise HTTPException(status_code=404, detail="Bill not found")
        _require_bill_type_permission(user, brow[0])
        rows = conn.execute(
            "SELECT id, kind, amount_cents, payment_method, payment_ref, reason, recorded_by, created_at "
            "FROM bill_transactions WHERE bill_id = %s ORDER BY id DESC",
            (bill_id,),
        ).fetchall()
    return [
        {
            "id": r[0],
            "kind": r[1],
            "amount": f"${r[2] / 100:.2f}",
            "amount_cents": r[2],
            "payment_method": r[3],
            "payment_ref": r[4],
            "reason": r[5],
            "recorded_by": r[6],
            "created_at": r[7].isoformat() if r[7] else None,
        }
        for r in rows
    ]


def _open_status(due_cents: int, paid_cents: int) -> str:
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
    from ..utilities import lock_utility_accounts
    lock_utility_accounts(conn, bill_id=bill_id)
    r = conn.execute(
        sql.SQL("SELECT {} FROM municipal_bills WHERE id = %s FOR UPDATE").format(sql.SQL(_BILL_COLS)),
        (bill_id,),
    ).fetchone()
    if not r:
        return None
    cur_status = (r[10] or "").strip().lower()
    if cur_status in ("paid", "waived", "refunded", "rolled_over", "certified_to_tax"):
        raise HTTPException(status_code=409, detail=f"Cannot record payment on a {cur_status} bill")
    due_cents = parse_fee_cents(r[8])
    prev_paid = parse_fee_cents(r[19] if len(r) > 19 else "")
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
    if row[2] == "utility" and row[3]:
        from ..utilities import sync_utility_account_balance
        sync_utility_account_balance(conn, row[3])
    record_audit(actor_username, "bill.payment_recorded", "municipal_bills", str(bill_id), f"{row[1]}: +${pay_cents / 100:.2f} via {method}", conn=conn)
    return row


@router.post("/bills/{bill_id}/record-payment")
def record_partial_or_full_payment(
    bill_id: int,
    body: RecordPaymentIn,
    user: dict = Depends(_require_billing_staff),
):
    # audit-exempt: _apply_bill_payment calls record_audit()
    clean_pay = _validate_bill_amount(body.payment_amount, field_name="payment_amount", allow_zero=False)
    pay_cents = parse_fee_cents(clean_pay)
    method = body.payment_method.strip() or "check"
    ref = body.payment_ref.strip()
    with pool.connection() as conn, conn.transaction():
        brow = conn.execute("SELECT bill_type FROM municipal_bills WHERE id = %s", (bill_id,)).fetchone()
        if not brow:
            raise HTTPException(status_code=404, detail="Bill not found")
        _require_bill_type_permission(user, brow[0])
        row = apply_bill_payment(
            conn, bill_id, pay_cents, method, ref, user["username"], allow_overpayment=body.allow_overpayment
        )
        if not row:
            raise HTTPException(status_code=404, detail="Bill not found")
    return _row_to_bill(row, include_private=True)


@router.post("/bills/{bill_id}/refund")
def record_bill_refund(
    bill_id: int,
    body: RefundIn,
    user: dict = Depends(_require_billing_staff),
):
    clean_refund = _validate_bill_amount(body.refund_amount, field_name="refund_amount", allow_zero=False)
    refund_cents = parse_fee_cents(clean_refund)
    method = body.refund_method.strip() or "check"
    ref = body.refund_ref.strip()
    reason = body.reason.strip()
    with pool.connection() as conn, conn.transaction():
        from ..utilities import lock_utility_accounts
        lock_utility_accounts(conn, bill_id=bill_id)
        r = conn.execute(
            sql.SQL("SELECT {} FROM municipal_bills WHERE id = %s FOR UPDATE").format(sql.SQL(_BILL_COLS)),
            (bill_id,),
        ).fetchone()
        if not r:
            raise HTTPException(status_code=404, detail="Bill not found")
        _require_bill_type_permission(user, r[2])
        cur_status = (r[10] or "").strip().lower()
        if cur_status == "certified_to_tax":
            raise HTTPException(status_code=409, detail="Cannot refund a bill certified to county property taxes")
        if cur_status == "rolled_over":
            raise HTTPException(status_code=409, detail="Cannot refund a rolled-over bill")
        due_cents = parse_fee_cents(r[8])
        prev_paid = parse_fee_cents(r[19] if len(r) > 19 else "")
        if prev_paid <= 0:
            raise HTTPException(status_code=400, detail="No recorded payments to refund")
        if refund_cents > prev_paid:
            raise HTTPException(status_code=400, detail="Refund amount exceeds amount paid")
        new_paid = prev_paid - refund_cents
        if body.cancel_debt and new_paid > 0:
            raise HTTPException(status_code=400, detail="Only a full refund can also cancel the bill")
        if cur_status == "waived":
            next_status = "waived"
        elif body.cancel_debt:
            next_status = "refunded"
        else:
            next_status = _open_status(due_cents, new_paid)
        row = conn.execute(
            sql.SQL(
                "UPDATE municipal_bills SET "
                "amount_paid = %s, payment_status = %s, "
                "paid_at = CASE WHEN %s = 'paid' THEN paid_at ELSE NULL END, "
                "updated_at = now() WHERE id = %s RETURNING {}"
            ).format(sql.SQL(_BILL_COLS)),
            (
                f"${new_paid / 100:.2f}",
                next_status,
                next_status,
                bill_id,
            ),
        ).fetchone()
        conn.execute(
            "INSERT INTO bill_transactions (bill_id, kind, amount_cents, payment_method, payment_ref, reason, recorded_by) "
            "VALUES (%s, 'refund', %s, %s, %s, %s, %s)",
            (bill_id, refund_cents, method, ref, reason, user["username"]),
        )
        if row[2] == "utility" and row[3]:
            from ..utilities import sync_utility_account_balance
            sync_utility_account_balance(conn, row[3])
    record_audit(user["username"], "bill.refund_recorded", "municipal_bills", str(bill_id), f"{row[1]}: -${refund_cents / 100:.2f} via {method} ({reason or 'refund'}); bill is now {next_status}")
    return _row_to_bill(row, include_private=True)


class ReopenIn(BaseModel):
    reason: str = Field(..., min_length=1, max_length=500)

    @field_validator("reason")
    @classmethod
    def _clean_reason(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Enter a reason for reopening this bill")
        return v.strip()


@router.post("/bills/{bill_id}/reopen")
def reopen_bill(bill_id: int, body: ReopenIn, user: dict = Depends(_require_billing_staff)):
    """Undo a mistaken paid, waived or refunded status. The last manual payment on a paid bill is voided."""
    with pool.connection() as conn, conn.transaction():
        from ..utilities import lock_utility_accounts
        lock_utility_accounts(conn, bill_id=bill_id)
        r = conn.execute(
            sql.SQL("SELECT {} FROM municipal_bills WHERE id = %s FOR UPDATE").format(sql.SQL(_BILL_COLS)),
            (bill_id,),
        ).fetchone()
        if not r:
            raise HTTPException(status_code=404, detail="Bill not found")
        _require_bill_type_permission(user, r[2])
        cur_status = (r[10] or "").strip().lower()
        if cur_status not in ("paid", "waived", "refunded"):
            raise HTTPException(status_code=409, detail=f"Cannot reopen a {cur_status} bill")
        due_cents = parse_fee_cents(r[8])
        paid_cents = parse_fee_cents(r[19])
        void_cents = 0
        if cur_status == "paid" and paid_cents > 0:
            last = conn.execute(
                "SELECT amount_cents, payment_method, payment_ref FROM bill_transactions "
                "WHERE bill_id = %s AND kind = 'payment' ORDER BY id DESC LIMIT 1",
                (bill_id,),
            ).fetchone()
            if last and last[1] == "stripe":
                raise HTTPException(status_code=409, detail="This bill was paid online. Record a refund instead of reopening it.")
            # Bills settled before payments were recorded have no ledger entry to void.
            void_cents = min(last[0], paid_cents) if last else paid_cents
            paid_cents -= void_cents
            conn.execute(
                "INSERT INTO bill_transactions (bill_id, kind, amount_cents, payment_method, payment_ref, reason, recorded_by) "
                "VALUES (%s, 'void', %s, %s, %s, %s, %s)",
                (bill_id, void_cents, last[1] if last else "", last[2] if last else "", body.reason, user["username"]),
            )
            if _open_status(due_cents, paid_cents) == "paid":
                raise HTTPException(status_code=409, detail="Earlier payments still cover this bill. Record a refund instead.")
        next_status = _open_status(due_cents, paid_cents)
        row = conn.execute(
            sql.SQL(
                "UPDATE municipal_bills SET payment_status = %s, amount_paid = %s, "
                "paid_at = CASE WHEN %s = 'paid' THEN paid_at ELSE NULL END, updated_at = now() "
                "WHERE id = %s RETURNING {}"
            ).format(sql.SQL(_BILL_COLS)),
            (next_status, f"${paid_cents / 100:.2f}" if paid_cents or r[19] else "", next_status, bill_id),
        ).fetchone()
        if row[2] == "utility" and row[3]:
            from ..utilities import sync_utility_account_balance
            sync_utility_account_balance(conn, row[3])
        record_audit(
            user["username"], "bill.reopened", "municipal_bills", str(bill_id),
            f"{row[1]}: {cur_status} -> {next_status}, voided ${void_cents / 100:.2f} ({body.reason})", conn=conn,
        )
    return _row_to_bill(row, include_private=True)


def _can_see_unapplied(user: dict, item_type: str, bill_type: str) -> bool:
    if has_permission(user, "settings.manage"):
        return True
    return item_type == "bill" and bill_type in _allowed_bill_types(user)


@router.get("/unapplied")
def list_unapplied_payments(user: dict = Depends(_require_billing_staff)):
    """Online payments that were captured but could not be credited, waiting for staff."""
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT id, session_id, item_type, item_id, bill_type, reference_number, amount_cents, currency, reason, created_at "
            "FROM unapplied_payments WHERE status = 'open' ORDER BY id ASC"
        ).fetchall()
    return [
        {
            "id": r[0],
            "session_id": r[1],
            "item_type": r[2],
            "item_id": r[3],
            "bill_type": r[4],
            "reference_number": r[5],
            "amount": f"${r[6] / 100:.2f}",
            "amount_cents": r[6],
            "currency": r[7],
            "reason": r[8],
            "created_at": r[9].isoformat() if r[9] else None,
        }
        for r in rows
        if _can_see_unapplied(user, r[2], r[4])
    ]


class ResolveUnappliedIn(BaseModel):
    action: Literal["apply_to_bill", "refunded", "other"]
    reference_number: str = Field(default="", max_length=64)
    note: str = Field(default="", max_length=500)
    allow_overpayment: bool = False


@router.post("/unapplied/{payment_id}/resolve")
def resolve_unapplied_payment(
    payment_id: int, body: ResolveUnappliedIn, user: dict = Depends(_require_billing_staff)
):
    """Credit a held payment to a bill, or record how it was settled outside DocketHall."""
    note = body.note.strip()
    if body.action == "other" and not note:
        raise HTTPException(status_code=400, detail="Enter a note explaining how this payment was handled")
    with pool.connection() as conn, conn.transaction():
        held = conn.execute(
            "SELECT status, item_type, bill_type, amount_cents, session_id, currency FROM unapplied_payments WHERE id = %s FOR UPDATE",
            (payment_id,),
        ).fetchone()
        if not held or not _can_see_unapplied(user, held[1], held[2]):
            raise HTTPException(status_code=404, detail="Payment not found")
        if held[0] != "open":
            raise HTTPException(status_code=409, detail="This payment has already been handled")
        if body.action == "apply_to_bill":
            if held[5] and held[5] != _load_stripe_row(conn)["currency"]:
                raise HTTPException(status_code=409, detail=f"This payment was made in {held[5].upper()}. Refund it in Stripe.")
            bill = conn.execute(
                "SELECT id, bill_type, reference_number FROM municipal_bills WHERE UPPER(reference_number) = UPPER(%s)",
                (body.reference_number.strip(),),
            ).fetchone()
            if not bill:
                raise HTTPException(status_code=404, detail="No bill has that reference number")
            _require_bill_type_permission(user, bill[1])
            apply_bill_payment(
                conn, bill[0], held[3], "stripe", held[4], user["username"], allow_overpayment=body.allow_overpayment
            )
            note = f"Applied to {bill[2]}. {note}".strip()
        conn.execute(
            "UPDATE unapplied_payments SET status = 'resolved', resolution = %s, resolution_note = %s, "
            "resolved_by = %s, resolved_at = now() WHERE id = %s",
            (body.action, note, user["username"], payment_id),
        )
        record_audit(
            user["username"], "payment.unapplied_resolved", "unapplied_payments", str(payment_id),
            f"${held[3] / 100:.2f}: {body.action} {note}".strip(), conn=conn,
        )
    return {"ok": True}


class ContestCitationIn(BaseModel):
    reference_number: str = Field(..., max_length=64)
    verify: str = Field(default="", max_length=64)
    reason: str = Field(default="", max_length=2000)


@router.post("/public/bills/contest", dependencies=[Depends(require_public_card_enabled("citations"))])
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
        from ..integrations import send_notification_email
        send_notification_email(
            "citations_contested",
            f"[DocketHall] Citation Contested: {ref}",
            f"Citation {ref} was contested online.\nReason: {reason}",
            link_path="/app#citations-manage",
            request=request,
            conn=conn,
        )
    return _row_to_bill(row, include_private=False)


