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

"""Bulk import of bills from CSV."""

import csv
import io
import secrets
import uuid
from decimal import Decimal
from itertools import chain, islice
from typing import NamedTuple

from fastapi import HTTPException, Request

from .. import mail
from ..email_addresses import validate_optional_email
from ..db import pool
from ..money import format_cents, read_cents
from ..registry import is_feature_enabled
from ..rows import Conn
from .account_balances import carry_charge_forward, lock_utility_accounts
from .bill_kinds import find_bill_kind
from .bill_queries import (
    bill_by_reference, insert_numbered_bill, open_utility_cents, upsert_open_bill, utility_accounts_billed,
)
from .bill_access import refuse_new_bills_while_off
from .bills import ALL_BILL_TYPES, _TERMINAL_BILL_STATUSES, lookup_hint, pay_link, read_bill_amount, require_bill_type_permission
from .schema import normalize_date
from ..dates import in_words


MAX_BILLS_CSV_ROWS = 5000


MAX_BILLS_CSV_EMAILS = 200


class _RowProblem(ValueError):
    """Why one row of an import was left out."""


class _ImportRow(NamedTuple):
    """One row that passed every check."""

    reference_number: str  # "" for one to be numbered here
    bill_type: str
    account_number: str
    payer_name: str
    payer_email: str
    service_address: str
    description: str
    amount_due: str
    due_date: str


class _Saved(NamedTuple):
    reference_number: str
    is_new: bool
    amount_due_cents: int  # what was saved, which a partly paid bill keeps


def _text(row: dict, column: str) -> str:
    return (row.get(column) or "").strip()


def _permitted_bill_type(row: dict, user: dict) -> str:
    """The row's type of bill. One this person may not import stops the whole file."""
    bill_type = (row.get("bill_type") or "utility").strip().lower()
    if bill_type not in ALL_BILL_TYPES:
        bill_type = "utility"
    require_bill_type_permission(user, bill_type)
    kind = find_bill_kind(bill_type)
    if kind and kind.import_feature and not is_feature_enabled(kind.module, kind.import_feature):
        raise HTTPException(status_code=404, detail=f"{kind.label} CSV import is turned off")
    refuse_new_bills_while_off(bill_type)
    return bill_type


def _check_row(row: dict, bill_type: str) -> _ImportRow:
    try:
        amount_due = read_bill_amount(row.get("amount_due") or "")
    except ValueError as exc:
        raise _RowProblem(f"Invalid amount_due: {exc}") from None
    try:
        payer_email = validate_optional_email(row.get("payer_email") or "")
    except ValueError:
        raise _RowProblem("Invalid payer_email") from None
    try:
        due_date = normalize_date(row.get("due_date") or "")
    except ValueError:
        raise _RowProblem("Invalid due_date; expected YYYY-MM-DD or MM/DD/YYYY") from None
    return _ImportRow(
        reference_number=_text(row, "reference_number").upper(),
        bill_type=bill_type,
        account_number=_text(row, "account_number"),
        payer_name=_text(row, "payer_name"),
        payer_email=payer_email,
        service_address=_text(row, "service_address"),
        description=_text(row, "description"),
        amount_due=amount_due,
        due_date=due_date,
    )


def _bill_values(bill: _ImportRow, username: str) -> dict:
    values = {**bill._asdict(), "amount_due_cents": read_cents(bill.amount_due), "created_by": username}
    del values["amount_due"]
    return values


def _add_numbered(conn: Conn, bill: _ImportRow, username: str) -> _Saved:
    """Add a bill that came without a reference number."""
    prefix = bill.bill_type[:4].upper()
    values = {**_bill_values(bill, username), "reference_number": f"{prefix}-TMP-{uuid.uuid4().hex[:8].upper()}"}
    added = insert_numbered_bill(conn, values, lambda bill_id: f"{prefix}-{bill_id:05d}-{secrets.token_hex(4).upper()}")
    return _Saved(added["reference_number"], True, values["amount_due_cents"])


def _save_row(conn: Conn, bill: _ImportRow, user: dict) -> _Saved:
    if not bill.reference_number:
        return _add_numbered(conn, bill, user["username"])
    existing = bill_by_reference(conn, bill.reference_number)
    if existing:
        require_bill_type_permission(user, existing["bill_type"])
        if (existing["payment_status"] or "").strip().lower() in _TERMINAL_BILL_STATUSES:
            raise _RowProblem(f"Bill is already {existing['payment_status']} and was not changed")
    kept = upsert_open_bill(conn, _bill_values(bill, user["username"]))
    if not kept:
        raise _RowProblem("Bill is already settled and was not changed")
    return _Saved(bill.reference_number, not existing, kept["amount_due_cents"])


def _email_text(bill: _ImportRow, saved: _Saved) -> tuple[str, str]:
    """The subject and body that tell the customer about the bill."""
    reference_number = saved.reference_number
    subject = f"[DocketHall] New {bill.bill_type.title()} Statement — {reference_number}"
    body = (
        f"Hello {bill.payer_name or 'Resident'},\n\nA municipal statement ({reference_number}) for {format_cents(saved.amount_due_cents)} "
        f"has been issued ({bill.description or bill.bill_type}). Due date: {in_words(bill.due_date) or 'Upon receipt'}.\n\n"
        f"{lookup_hint(bill.bill_type, reference_number)}"
    )
    return subject, body


def _lock_accounts(conn: Conn, rows: list[dict]) -> set[str]:
    """Lock every utility account the file names, or that a bill it names belongs to now. Returns their numbers."""
    billed = utility_accounts_billed(conn, [_text(r, "reference_number").upper() for r in rows])
    numbers = {number.strip().upper() for number in [_text(r, "account_number") for r in rows] + billed}
    lock_utility_accounts(conn, numbers)
    return numbers - {""}


def _update_balances(conn: Conn, accounts: set[str], owed_before: dict[str, int]) -> None:
    """Add what the import changed, so that an opening balance or credit with no bill behind it is kept."""
    owed = open_utility_cents(conn, accounts)
    for number in sorted(accounts):
        change = owed.get(number, 0) - owed_before.get(number, 0)
        if change:
            carry_charge_forward(conn, number, Decimal(change) / 100)


def import_bills(raw: bytes, user: dict, *, send_emails: bool, request: Request) -> dict:
    """Save every acceptable row, with its email, in one transaction. The others are reported back."""
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig", errors="replace")))
    saved: list[tuple[_ImportRow, _Saved]] = []
    errors: list[dict] = []
    with pool.connection() as conn, conn.transaction():
        listed = list(islice(reader, MAX_BILLS_CSV_ROWS))
        accounts = _lock_accounts(conn, listed)
        owed_before = open_utility_cents(conn, accounts)
        for row_number, row in enumerate(chain(listed, reader), start=2):
            if row_number - 1 > MAX_BILLS_CSV_ROWS:
                raise HTTPException(status_code=400, detail=f"CSV import exceeds maximum of {MAX_BILLS_CSV_ROWS} rows")
            bill_type = _permitted_bill_type(row, user)
            try:
                bill = _check_row(row, bill_type)
                saved.append((bill, _save_row(conn, bill, user)))
            except _RowProblem as problem:
                label = _text(row, "reference_number").upper() or (row.get("account_number") or row.get("payer_name") or "").strip()
                errors.append({"row": row_number, "reference_number": label, "error": str(problem)})
        _update_balances(conn, accounts, owed_before)
        to_email = [(bill, done) for bill, done in saved if send_emails and bill.payer_email][:MAX_BILLS_CSV_EMAILS]
        emailed = 0
        for bill, done in to_email:
            subject, body = _email_text(bill, done)
            emailed += bool(mail.send_direct_email([bill.payer_email], subject, body, link_path=pay_link(done.reference_number), request=request, conn=conn))
    created = sum(done.is_new for _, done in saved)
    return {
        "created": created, "updated": len(saved) - created, "skipped": len(errors),
        "emailed": emailed, "errors": errors,
    }
