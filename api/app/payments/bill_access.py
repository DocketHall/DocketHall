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

"""Who may see and handle a bill: staff by its type, and a customer by what they can read off it."""

import hmac
import re
from typing import get_args
from urllib.parse import quote

from fastapi import HTTPException, Request
from psycopg import sql

from ..auth.roles import has_permission
from ..auth.sessions import current_user, require_permission
from ..db import pool
from ..env import constant_time_equal
from ..lookup_guard import BillGuard
from ..money import parse_fee_cents
from ..registry import is_module_enabled
from ..rows import Conn, Row
from .bill_fields import BILL_AMOUNT_RE, BillType
from .bill_kinds import bill_kinds, find_bill_kind, types_in_use
from .bill_queries import BILL_COLS


def require_billing_staff(request: Request) -> dict:
    """Staff who handle at least one type of bill."""
    return require_permission("billing.manage", *(kind.permission for kind in bill_kinds()))(request)


ALL_BILL_TYPES = frozenset(get_args(BillType))


def bill_types_allowed_for(user: dict) -> set[str]:
    if has_permission(user, "billing.manage"):
        return set(ALL_BILL_TYPES)
    return {kind.bill_type for kind in bill_kinds() if has_permission(user, kind.permission)}


def require_bill_type_permission(user: dict, bill_type: str) -> None:
    btype = (bill_type or "").strip().lower()
    if btype not in bill_types_allowed_for(user):
        raise HTTPException(status_code=403, detail=f"Insufficient permissions for {btype or 'this'} billing")


def refuse_new_bills_while_off(bill_type: str) -> None:
    """Bills are added only while the module that issues them is on. Those already there can still be paid and corrected."""
    kind = find_bill_kind(bill_type)
    if not kind or (kind.module and not is_module_enabled(kind.module)):
        raise HTTPException(
            status_code=404, detail=f"{kind.label if kind else bill_type.title()} bills cannot be added while their module is turned off"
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


def _bill_amounts_cents(row: Row) -> set[int]:
    """Amounts a customer may read off this bill: billed, still owed, and billed before a late fee."""
    due = row["amount_due_cents"] or 0
    items = row["line_items"] if isinstance(row["line_items"], list) else []
    late = sum(parse_fee_cents(i.get("amount")) for i in items if isinstance(i, dict) and i.get("label") == "Past-Due Late Fee")
    paid = row["amount_paid_cents"] or 0
    return {c for c in (due, due - late, due - paid) if c > 0}


def _is_billed_to_account(bill_type: str) -> bool:
    kind = find_bill_kind(bill_type)
    return bool(kind and kind.accounts)


def _matches_bill_amount(row: Row, verify: str) -> bool:
    v = (verify or "").strip()
    return bool(BILL_AMOUNT_RE.match(v)) and parse_fee_cents(v) in _bill_amounts_cents(row)


def _account_is_in_reference(row: Row) -> bool:
    """A citation's reference may be built from its complaint number, which then proves nothing more."""
    kind = find_bill_kind(row["bill_type"])
    account = (row["account_number"] or "").strip().upper()
    return bool(kind and kind.account_in_reference and account and account in (row["reference_number"] or "").upper())


def _amount_is_proof(bill_type: str) -> bool:
    kind = find_bill_kind(bill_type)
    return bool(kind and kind.amount_is_proof)


def _street_number(row: Row) -> str:
    street = _STREET_NUMBER_RE.match((row["service_address"] or "").strip().lower())
    return street.group(1) if street else ""


def _matches_customer(row: Row, value: str) -> bool:
    """Whether this is the street number, or the last or business name, on the bill."""
    return bool(value) and (
        value == _street_number(row) or (len(value) > 1 and _matches_last_name(row["payer_name"] or "", value))
    )


def _matches_bill_verify(row: Row, verify: str) -> bool:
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
    if _matches_customer(row, v):
        return True
    has_other_detail = bool(account or _street_number(row) or (row["payer_name"] or "").strip())
    return (_amount_is_proof(row["bill_type"]) or not has_other_detail) and _matches_bill_amount(row, verify)


# An account lookup may be verified with the customer on one of this many newest bills, not with an earlier customer.
_RECENT_BILLS_FOR_PROOF = 3


def _matches_account_verify(rows: list[Row], verify: str) -> bool:
    """Verify an account lookup with a reference number of its bills, or the customer's street number or last name.

    An amount is no proof here: many accounts are billed the same, so one amount would open account after account.
    """
    v = (verify or "").strip().upper()
    if not v:
        return False
    if any(hmac.compare_digest(v.encode(), str(r["reference_number"] or "").strip().upper().encode()) for r in rows):
        return True
    # A citation's account is its complaint, whose number and address others may know.
    newest = sorted((r for r in rows if _is_billed_to_account(r["bill_type"])), key=lambda r: r["id"], reverse=True)
    return any(_matches_customer(r, _clean_proof(verify)) for r in newest[:_RECENT_BILLS_FOR_PROOF])


_guard = BillGuard()


def _owns_bill(user: dict | None, row: Row) -> bool:
    """The signed-in customer whose verified email address is on the bill."""
    email = ((user or {}).get("email") or "").strip().lower()
    return bool(email and (user or {}).get("email_verified") and email == (row["payer_email"] or "").strip().lower())


def may_open_online(user: dict | None, row: Row, public_types: set[str]) -> bool:
    """Whether a bill may be shown on the pay page. Its owner sees every type that My Account lists."""
    return row["bill_type"] in public_types or (_owns_bill(user, row) and row["bill_type"] in types_in_use())


def pay_link(reference_number: str) -> str:
    """Pay Bills page with the reference filled in; the customer adds the second detail."""
    return f"/pay?ref={quote(reference_number, safe='')}"


def lookup_hint(bill_type: str, reference_number: str) -> str:
    """How to find an emailed bill online."""
    details = "account number, street number, or last name" + (", or the amount billed" if _amount_is_proof(bill_type) else "")
    return f"Look up and pay online with Reference #{reference_number} and one more detail from your bill: your {details}."


BILL_VERIFY_REQUIRED = "Bill not found. Check the reference number and the second detail from your bill."


def require_bill_number(row: Row | None, typed: str, request: Request) -> Row:
    """The bill, if this is its reference number. A wrong number is answered and counted like a wrong second detail."""
    term = typed.strip()
    _guard.refuse_if_waiting(term, request)
    expected = str(row["reference_number"] or "").strip() if row else ""
    if row and term and expected and constant_time_equal(term.upper(), expected.upper()):
        return row
    if term:
        _guard.record_wrong_detail(term, request)
    raise HTTPException(status_code=404, detail=BILL_VERIFY_REQUIRED)


def load_verified_public_bill(conn: Conn, reference_number: str, verify: str, request: Request) -> Row:
    """The bill with this reference, for its signed-in owner or anyone who also knows a second detail."""
    term = reference_number.strip()
    row = conn.execute(
        sql.SQL("SELECT {} FROM municipal_bills WHERE UPPER(reference_number) = UPPER(%s)").format(sql.SQL(BILL_COLS)),
        (term,),
    ).fetchone()
    if row and _owns_bill(current_user(request), row):
        return row
    _guard.refuse_if_waiting(term, request)
    if row and _matches_bill_verify(row, verify):
        return row
    if verify.strip():
        _guard.record_wrong_detail(term, request)
    raise HTTPException(status_code=404, detail=BILL_VERIFY_REQUIRED)


def find_public_bills(term: str, verify: str, user: dict | None, request: Request) -> list[Row]:
    """The bills with this reference or account number that this person has shown they may see."""
    with pool.connection() as conn:
        ref_rows = conn.execute(
            sql.SQL("SELECT {} FROM municipal_bills WHERE UPPER(reference_number) = UPPER(%s)").format(
                sql.SQL(BILL_COLS)
            ),
            (term,),
        ).fetchall()
        acct_rows = conn.execute(
            sql.SQL(
                "SELECT {} FROM municipal_bills "
                "WHERE account_number != '' AND UPPER(account_number) = UPPER(%s) "
                "ORDER BY (payment_status IN ('unpaid', 'partial')) DESC, id DESC LIMIT 20"
            ).format(sql.SQL(BILL_COLS)),
            (term,),
        ).fetchall()
    acct_rows = [r for r in acct_rows if not _account_is_in_reference(r)]
    rows = [r for r in ref_rows if _owns_bill(user, r)] or [r for r in acct_rows if _owns_bill(user, r)]
    if not rows:
        _guard.refuse_if_waiting(term, request)
        rows = [r for r in ref_rows if _matches_bill_verify(r, verify)]
        if not rows and _matches_account_verify(acct_rows, verify):
            rows = acct_rows
        if not rows and verify.strip():
            _guard.record_wrong_detail(term, request)
    return rows
