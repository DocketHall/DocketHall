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

from datetime import date
import secrets
import uuid
from typing import NamedTuple, get_args

from fastapi import HTTPException

from ..messages import mail
from ..saving.ask_first import ask_first
from ..values.dates import day_text, read_date
from ..audit import record_audit
from ..answers.csv_utils import read_csv_upload
from ..values.email_addresses import validate_optional_email
from ..db import pool
from ..values.money import cents_above_zero, format_cents
from ..registry import is_feature_enabled
from ..db.rows import Conn, Row
from .account_balances import carry_charge_forward, lock_utility_accounts
from .bill_kinds import find_bill_kind
from .bill_queries import (
    insert_numbered_bill, locked_bill_by_reference, open_utility_cents, partly_paid_bills, upsert_open_bill, utility_accounts_billed,
)
from .bill_access import BillType, refuse_new_bills_while_off
from .bill_emails import email_new_bill
from ..text.words import counted, in_sentence, words_for
from .bill_status import OPEN_BILL_STATUSES, late_fee_cents, less_than_paid, open_status, owed_cents
from .bills import ALL_BILL_TYPES, require_bill_type_permission
from .paid_bills import go_on_if_paid, lock_before_payment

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
    amount_due_cents: int
    due_date: date | None


class _Saved(NamedTuple):
    reference_number: str
    is_new: bool
    owed_cents: int  # now, after what was paid before
    bill_id: int = 0  # of a bill that was there before
    changes: list[dict] = []  # what is different on a bill that was there before


def _text(row: dict, column: str) -> str:
    return (row.get(column) or "").strip()


def _permitted_bill_type(row: dict, user: dict) -> str:
    """The row's type of bill. A row without a known one is left out. One this person may not import stops the whole file."""
    typed = _text(row, "bill_type")
    bill_type = typed.lower()
    if bill_type not in ALL_BILL_TYPES:
        found = f'Unknown bill_type "{typed[:40]}"' if typed else "Missing bill_type"
        raise _RowProblem(f"{found}; expected one of: {', '.join(get_args(BillType))}")
    require_bill_type_permission(user, bill_type)
    kind = find_bill_kind(bill_type)
    if kind and kind.import_feature and not is_feature_enabled(kind.module, kind.import_feature):
        raise HTTPException(status_code=404, detail=f"{kind.label} CSV import is turned off")
    refuse_new_bills_while_off(bill_type)
    return bill_type


def _check_row(row: dict, bill_type: str) -> _ImportRow:
    try:
        amount_due_cents = cents_above_zero(row.get("amount_due"))
    except ValueError as exc:
        raise _RowProblem(f"Invalid amount_due: {exc}") from None
    try:
        payer_email = validate_optional_email(row.get("payer_email") or "")
    except ValueError:
        raise _RowProblem("Invalid payer_email") from None
    try:
        typed_due = _text(row, "due_date")
        due_date = read_date(typed_due) if typed_due else None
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
        amount_due_cents=amount_due_cents,
        due_date=due_date,
    )


def _bill_values(bill: _ImportRow, username: str) -> dict:
    return {**bill._asdict(), "created_by": username}


def _add_numbered(conn: Conn, bill: _ImportRow, username: str) -> _Saved:
    """Add a bill that came without a reference number."""
    prefix = bill.bill_type[:4].upper()
    values = {**_bill_values(bill, username), "reference_number": f"{prefix}-TMP-{uuid.uuid4().hex[:8].upper()}"}
    added = insert_numbered_bill(conn, values, lambda bill_id: f"{prefix}-{bill_id:05d}-{secrets.token_hex(4).upper()}")
    return _Saved(added["reference_number"], True, values["amount_due_cents"])


_SHOWN = {
    "bill_type": "Type", "account_number": "Account #", "payer_name": "Payer", "payer_email": "Email",
    "service_address": "Address", "description": "Description", "amount_due_cents": "Amount due", "due_date": "Due date",
    "payment_status": "Status",
}


def _changes(before: Row, after: Row) -> list[dict]:
    """Each detail that the import changes, as staff read it. A late fee stays, and is named with the amount that it is part of."""
    fee = late_fee_cents(before)

    def shown(bill: Row, column: str) -> str:
        if column == "payment_status":
            return words_for("bill_status", bill[column])
        if column != "amount_due_cents":
            return day_text(bill[column]) if column == "due_date" else bill[column] or ""
        with_fee = f" ({format_cents(bill[column] - fee)} and a late fee of {format_cents(fee)})" if fee else ""
        return f"{format_cents(bill[column])}{with_fee}"

    return [
        {"field": label, "before": shown(before, column), "after": shown(after, column)}
        for column, label in _SHOWN.items() if before[column] != after[column]
    ]


# A question that names more is not read.
_ROWS_NAMED = 20


def _name_rows(rows: list[str], others: str) -> list[str]:
    """The first rows, and how many more there are. `others` says what is the matter with those."""
    more = len(rows) - _ROWS_NAMED
    return [*rows[:_ROWS_NAMED], f"{counted(more, 'more row')} {others}." if more > 0 else ""]


def _for_nobody(row_number: int, bill: _ImportRow, reference: str) -> str:
    """What to say about a bill that names nobody and nothing to send it to, or ""."""
    return "" if bill.payer_name or bill.payer_email or bill.service_address or bill.account_number else f"Row {row_number}, {reference}: no payer and no address."


def _ask_before_import(conn: Conn, rows: int, new: int, changed: list[dict], to_email: int, for_nobody: list[str], left_out: list[dict]) -> None:
    """Ask before bills that were there before are changed, a group is emailed, or a bill is made out to nobody.

    A few new bills need no question. One that is asked also names the rows that are left out, and why.
    """
    emails = to_email if mail.is_set_up(conn) else 0
    if not changed and emails < 2 and not for_nobody:
        return
    title = f"Import {counted(new if changed else rows, 'bill')}?"
    if changed:
        change = f"hange {counted(len(changed), 'bill')} that you already have?"
        title = f"{title[:-1]} and c{change}" if new else f"C{change}"
    ask_first(
        "import_bills",
        title,
        because=[
            f"{counted(emails, 'email')} will be sent to payers." if emails else "",
            *(
                f"Row {bill['row']}, {bill['reference_number']}: "
                + "; ".join(f"{c['field']}: {c['before'] or 'blank'} → {c['after'] or 'blank'}" for c in bill["changes"])
                for bill in changed
            ),
            *_name_rows(for_nobody, "without a payer or an address"),
            *_name_rows([f"Row {row['row']}, {row['reference_number'] or 'no number'}: {row['error']}." for row in left_out], "will be left out"),
        ],
        button="Import these changes" if changed else "Import and email" if emails else "Import",
        danger=bool(changed),
    )


def _audit_changes(conn: Conn, changed: list[dict], username: str) -> None:
    for bill in changed:
        what = "; ".join(f"{c['field']}: {c['before'] or 'blank'} -> {c['after'] or 'blank'}" for c in bill["changes"])
        record_audit(
            username, "bill.updated", "municipal_bills", bill["bill_id"],
            f"CSV import changed bill {bill['reference_number']}. {what}", conn=conn,
        )


def _saved(kept: Row, before: Row | None) -> _Saved:
    owed = owed_cents(kept)
    if not before:
        return _Saved(kept["reference_number"], True, owed)
    return _Saved(kept["reference_number"], False, owed, before["id"], _changes(before, kept))


def _save_row(conn: Conn, bill: _ImportRow, user: dict) -> _Saved:
    if not bill.reference_number:
        return _add_numbered(conn, bill, user["username"])
    existing = locked_bill_by_reference(conn, bill.reference_number)
    if existing:
        require_bill_type_permission(user, existing["bill_type"])
        if existing["payment_status"] not in OPEN_BILL_STATUSES:
            raise _RowProblem(f"Bill is already {in_sentence('bill_status', existing['payment_status'])} and was not changed")
    paid_cents = (existing["amount_paid_cents"] or 0) if existing else 0
    # A file knows nothing of a late fee charged here, so that stays on top of its amount.
    due_cents = bill.amount_due_cents + (late_fee_cents(existing) if existing else 0)
    if problem := less_than_paid(due_cents, paid_cents):
        raise _RowProblem(f"{problem}. Nothing in this row was changed")
    kept = upsert_open_bill(conn, {
        **_bill_values(bill, user["username"]), "amount_due_cents": due_cents, "payment_status": open_status(due_cents, paid_cents),
    })
    if not kept:
        raise _RowProblem("Bill is already closed and was not changed")
    go_on_if_paid(conn, kept, actor=user["username"])
    return _saved(kept, existing)


def _lock_accounts(conn: Conn, rows: list[dict]) -> list[int]:
    """Lock every utility account the file names, or that a bill it names belongs to now. Returns their IDs."""
    references = [_text(r, "reference_number").upper() for r in rows]
    # A lower amount can settle a partly paid bill, and what waits for that is locked before the accounts.
    for bill_id in partly_paid_bills(conn, references):
        lock_before_payment(conn, bill_id)
    return lock_utility_accounts(conn, [_text(r, "account_number") for r in rows], ids=utility_accounts_billed(conn, references))


def _update_balances(conn: Conn, accounts: list[int], owed_before: dict[int, int]) -> None:
    """Add what the import changed, so that an opening balance or credit with no bill behind it is kept."""
    owed = open_utility_cents(conn, accounts)
    for account in accounts:
        carry_charge_forward(conn, account, owed.get(account, 0) - owed_before.get(account, 0))


def import_bills(raw: bytes, user: dict, *, send_emails: bool) -> dict:
    """Save every acceptable row, with its email, in one transaction. The others are reported back.

    Changes to bills that were there before wait, with the whole file, until staff agree to them.
    """
    listed = read_csv_upload(raw)
    saved: list[tuple[_ImportRow, _Saved]] = []
    errors: list[dict] = []
    changed: list[dict] = []
    for_nobody: list[str] = []
    added: set[str] = set()  # by this file, which may list one again
    with pool.connection() as conn, conn.transaction():
        accounts = _lock_accounts(conn, listed)
        owed_before = open_utility_cents(conn, accounts)
        for row_number, row in enumerate(listed, start=2):
            try:
                bill = _check_row(row, _permitted_bill_type(row, user))
                done = _save_row(conn, bill, user)
            except _RowProblem as problem:
                label = _text(row, "reference_number").upper() or (row.get("account_number") or row.get("payer_name") or "").strip()
                errors.append({"row": row_number, "reference_number": label, "error": str(problem)})
                continue
            saved.append((bill, done))
            if nobody := _for_nobody(row_number, bill, done.reference_number):
                for_nobody.append(nobody)
            if done.is_new:
                added.add(done.reference_number)
            elif done.changes and done.reference_number not in added:
                changed.append({
                    "row": row_number, "bill_id": done.bill_id, "reference_number": done.reference_number, "changes": done.changes,
                })
        # The last row about a bill says what it is now. Only news about money still owed is worth an email.
        latest = {done.reference_number: (bill, done) for bill, done in saved if done.reference_number in added or done.changes}
        to_email = [
            (bill, done) for bill, done in latest.values() if send_emails and bill.payer_email and done.owed_cents > 0
        ][:MAX_BILLS_CSV_EMAILS]
        _ask_before_import(conn, len(saved), len(added), changed, len(to_email), for_nobody, errors)
        _audit_changes(conn, changed, user["username"])
        _update_balances(conn, accounts, owed_before)
        emailed = 0
        for bill, done in to_email:
            emailed += email_new_bill(
                conn, email=bill.payer_email, name=bill.payer_name, bill_type=bill.bill_type,
                reference_number=done.reference_number, amount_cents=done.owed_cents,
                description=bill.description, due_date=bill.due_date, changed=done.reference_number not in added,
            )
        created = sum(done.is_new for _, done in saved)
        counts = {"created": created, "updated": len(saved) - created, "skipped": len(errors), "emailed": emailed}
        summary = ", ".join(f"{what}={count}" for what, count in counts.items())
        record_audit(user["username"], "bill.import_csv", "municipal_bills", "csv_import", summary, conn=conn)
    return {**counts, "errors": errors}
