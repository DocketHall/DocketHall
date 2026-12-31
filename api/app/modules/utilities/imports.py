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

"""Bulk import of meter readings and balances from CSV."""

import math
import re
import uuid
from typing import NamedTuple

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from psycopg import sql
from psycopg.types.json import Jsonb

from ...values.dates import day_from, iso_date
from ...saving.ask_first import ask_first
from ...audit import record_audit
from ...auth.config import require_not_demo_mode
from ...values.email_addresses import checked_email
from ...answers.csv_utils import csv_download, read_csv_upload
from ...storage import SPREADSHEET, read_upload
from ...db import pool
from ...payments.bill_emails import waits_for_release
from ...payments.bill_fields import row_to_bill
from ...payments.bill_queries import BILL_COLS as _BILL_COLS
from ...payments.bill_queries import give_bills_their_account, insert_bill
from ...payments.carried_debt import roll_over_earlier_statements
from ...payments.mailing_addresses import split_city_line
from .balances import BACKWARDS_READING, dropped_balance_message, drops_balance, lock_utility_accounts
from .billed_periods import BilledUsage, Usage, service_period, statement_description, usage_of_row
from .common import INSIDE, OUTSIDE, _SETTINGS_COLS, require_utilities_staff, row_to_settings
from .queries import is_outside_city
from .rates import OutsideRatesMissing, ZeroRate, late_fee_label, calculate_utility_charges, credit_note, off_typed, rates_note
from ...values.money import format_cents, read_cents, read_signed_cents
from ...db.rows import Conn, returned_row
from ...text.words import counted
from .staff_answers import CsvBatchResultOut


router = APIRouter()

_CSV_HEADERS = [
    "account_number",
    "customer_name",
    "customer_email",
    "mailing_address_line1",
    "mailing_address_line2",
    "mailing_city",
    "mailing_state",
    "mailing_zip",
    "service_address",
    "billing_cycle",
    "billing_date",
    "due_date",
    "service_period_from",
    "service_period_to",
    "previous_balance",
    "payments",
    "adjustments",
    "meter_id",
    "prev_date",
    "cur_date",
    "prev_read",
    "cur_read",
    "total_consumption",
    "outside_city",
]


@router.get("/csv-template", response_class=Response)
def download_utility_csv_template(_: dict = Depends(require_utilities_staff)):
    lines: list[list] = [_CSV_HEADERS]
    lines.append([
        "1001-01", "JANE DOE", "jane.doe@example.com", "123 MAPLE AVE", "", "OAKDALE", "MN", "55000",
        "123 MAPLE AVE", "1", "2026-11-19", "2027-01-05", "2026-08-16", "2026-11-16",
        "", "0.00", "0.00", "10000001", "2026-08-16", "2026-11-16", "100000", "105400", "5400", "",
    ])
    lines.append([
        "1001-02", "JOHN SMITH", "john.smith@example.com", "456 OAK ST", "APT 4", "OAKDALE", "MN", "55000",
        "456 OAK ST", "1", "2026-11-19", "2027-01-05", "2026-08-16", "2026-11-16",
        "", "0.00", "0.00", "10000002", "2026-08-16", "2026-11-16", "50200", "54100", "", "",
    ])
    return csv_download("utility_billing_template.csv", lines, log=None)


def _amount_field(row: dict, key: str) -> int:
    """The cents of an amount, or a credit such as -5.00. Blank is nothing."""
    raw = str(row.get(key) or "").strip()
    try:
        cents = read_signed_cents(raw) or 0
    except ValueError:
        raise ValueError(f'Invalid {key} "{raw[:40]}"; expected an amount, such as 1,234.50') from None
    if abs(cents) > 100_000_000_000:
        raise ValueError(f"{key} is too large")
    return cents


def _num_field(row: dict, key: str, default: float = 0.0) -> float:
    raw = str(row.get(key) or "").strip().replace(",", "")
    if not raw:
        return default
    try:
        val = float(raw)
    except ValueError:
        raise ValueError(f'Invalid {key} "{raw[:40]}"; expected a number') from None
    if not math.isfinite(val) or abs(val) > 1_000_000_000:
        raise ValueError(f"Invalid numeric value for {key}")
    return val


_YES = {"yes", "y", "true", "1", OUTSIDE.lower(), "outside"}
_NO = {"no", "n", "false", "0", INSIDE.lower(), "inside"}


def _imported_side(row: dict, stored: bool) -> bool:
    """Whether the file says the account is outside the city, or else what the account says."""
    typed = row.get("outside_city", "").lower()
    if not typed:
        return stored
    if typed not in _YES | _NO:
        raise _RowProblem("Invalid outside_city; expected yes, no or blank")
    return typed in _YES


def _imported_previous_balance(conn: Conn, row: dict, account_number: str) -> tuple[int, int, str]:
    """In cents: the balance in the file, or else the one on the account; what the account owed, for a new one what the file says; what to say.

    A figure that would drop debt or credit is refused. A zero is what many programs write for "not known", so it keeps a credit.
    """
    ex_acct = conn.execute(
        "SELECT previous_balance_cents FROM utility_accounts WHERE UPPER(account_number) = UPPER(%s)",
        (account_number,),
    ).fetchone()
    owed = ex_acct["previous_balance_cents"] if ex_acct else 0
    if not str(row.get("previous_balance", "") or "").strip():
        return owed, owed, ""
    typed = _amount_field(row, "previous_balance")
    if typed == 0 and owed < 0:
        credit = format_cents(-owed)
        return owed, owed, f"The file says 0.00 as the previous balance, but the account has a credit of {credit}. The credit was used."
    if drops_balance(typed, owed):
        raise _RowProblem(dropped_balance_message(typed, owed))
    return typed, owed if ex_acct else typed, ""


class _RowProblem(ValueError):
    """Why one row of an import was left out."""


def _imported_address(row: dict) -> dict:
    """The mailing address in the file, as statements and accounts keep it.

    Its city, state and ZIP come from their own columns, or else from a second line such as "Oakdale, MN 55000". They are taken
    together, so that a new city never joins the old ZIP on the account.
    """
    city, state, zip_code = (row.get(f"mailing_{part}", "") for part in ("city", "state", "zip"))
    if not (city or state or zip_code):
        city, state, zip_code = split_city_line(row.get("mailing_address_line2", ""))
    elif not (city and state and zip_code):
        raise _RowProblem("Fill in mailing_city, mailing_state and mailing_zip together, or leave all three blank")
    elif not re.fullmatch(r"[A-Za-z]{2}", state):
        raise _RowProblem("Invalid mailing_state; expected two letters, such as MN")
    elif not re.fullmatch(r"[0-9]{5}(-[0-9]{4})?", zip_code):
        raise _RowProblem("Invalid mailing_zip; expected 5 digits, such as 55000, or 55000-1234. A spreadsheet can drop a first 0")
    return {
        "mailing_address_line1": row.get("mailing_address_line1", ""), "mailing_address_line2": row.get("mailing_address_line2", ""),
        "mailing_city": city, "mailing_state": state.upper(), "mailing_zip": zip_code,
    }


class _ImportRow(NamedTuple):
    """One row that passed every check, with what was worked out from it."""

    account_number: str
    customer_name: str
    customer_email: str
    due_date: str
    read_on: str  # the day of the reading, or of the end of the period
    prev_read: float
    cur_read: float
    meter_cons: float
    total_cons: float
    calc: dict
    usage: Usage
    address: dict
    moved: bool  # to the other side of the city limits, or added outside them
    note: str  # what staff should know, though the row was billed
    owed_before: int  # in cents
    off: int  # in cents: typed in the file to take off the statement


def _check_utility_row(conn: Conn, row: dict, settings: dict, billed: BilledUsage) -> _ImportRow:
    """Validate one row and calculate its charges."""
    account_number = row.get("account_number", "").strip().upper()
    customer_name = row.get("customer_name", "")
    if not account_number or not customer_name:
        raise _RowProblem("Missing account_number or customer_name")
    try:
        customer_email = checked_email(row.get("customer_email", ""))
    except HTTPException:
        raise _RowProblem("Invalid customer_email") from None
    try:
        due_date = iso_date(row.get("due_date", ""))
    except ValueError:
        raise _RowProblem("Invalid due_date; expected YYYY-MM-DD or MM/DD/YYYY") from None
    try:
        read_on = iso_date(row.get("cur_date") or row.get("service_period_to", ""))
    except ValueError:
        raise _RowProblem("Invalid cur_date or service_period_to; expected YYYY-MM-DD or MM/DD/YYYY") from None

    address = _imported_address(row)
    try:
        prev_read = _num_field(row, "prev_read", 0.0)
        cur_read = _num_field(row, "cur_read", 0.0)
        meter_cons = max(0.0, cur_read - prev_read)
        total_cons_raw = row.get("total_consumption", "")
        if cur_read < prev_read and not total_cons_raw:
            raise _RowProblem(f"{BACKWARDS_READING} For a replaced or rolled-over meter, enter the usage in total_consumption.")
        total_cons = _num_field(row, "total_consumption", meter_cons) if total_cons_raw else meter_cons
        usage = usage_of_row(row, (prev_read, cur_read), total_cons)
        billed.refuse_second_bill(account_number, usage)
        prev_bal, owed_before, note = _imported_previous_balance(conn, row, account_number)
        pmt = _amount_field(row, "payments")
        adj = _amount_field(row, "adjustments")
    except ValueError as exc:
        raise _RowProblem(str(exc)) from None

    stored = is_outside_city(conn, account_number)
    outside_city = _imported_side(row, stored)
    try:
        calc = calculate_utility_charges(
            settings,
            outside_city=outside_city,
            water_consumption=total_cons,
            previous_balance_cents=prev_bal,
            payments_cents=pmt,
            adjustments_cents=adj,
        )
    except OutsideRatesMissing as exc:
        raise _RowProblem(str(exc)) from None
    if calc["total_due_cents"] < 0:
        raise _RowProblem("Calculated total due cannot be negative")
    return _ImportRow(
        account_number, customer_name, customer_email, due_date, read_on, prev_read, cur_read, meter_cons, total_cons, calc,
        usage, address, moved=outside_city != stored, note=note,
        owed_before=owed_before, off=off_typed(pmt, adj),
    )


def _imported_meter_rows(row: dict, checked: _ImportRow) -> list[dict]:
    """The meter reading shown on the statement, when the file names a meter."""
    meter_id = row.get("meter_id", "")
    prev_date = row.get("prev_date") or row.get("service_period_from", "")
    cur_date = checked.read_on
    prev_read, cur_read, meter_cons = checked.prev_read, checked.cur_read, checked.meter_cons
    meter_rows = []
    if meter_id:
        meter_rows.append({
            "meter_id": meter_id,
            "prev_date": prev_date,
            "cur_date": cur_date,
            "prev_read": prev_read,
            "cur_read": cur_read,
            "prev_read_display": f"{int(prev_read):,}" if prev_read.is_integer() else f"{prev_read:,}",
            "cur_read_display": f"{int(cur_read):,}" if cur_read.is_integer() else f"{cur_read:,}",
            "consumption": meter_cons,
            "consumption_display": f"{int(meter_cons):,}" if meter_cons.is_integer() else f"{meter_cons:,}",
        })
    return meter_rows


def _imported_statement_meta(row: dict, checked: _ImportRow, settings: dict, service_period: str) -> dict:
    """What the printed statement needs, frozen as it was at import."""
    calc, total_cons = checked.calc, checked.total_cons
    account_number, customer_name, due_date = checked.account_number, checked.customer_name, checked.due_date
    total_cons_display = f"{int(total_cons):,}" if float(total_cons).is_integer() else f"{total_cons:,}"
    billing_date = row.get("billing_date", "")
    service_addr = row.get("service_address") or row.get("mailing_address_line1", "")
    cycle = row.get("billing_cycle") or "1"
    return {
        "utility_name": settings["utility_name"],
        "utility_address_line1": settings["utility_address_line1"],
        "utility_address_line2": settings["utility_address_line2"],
        "billing_phone": settings["billing_phone"],
        "water_emergency_phone": settings["water_emergency_phone"],
        "sewer_emergency_phone": settings["sewer_emergency_phone"],
        "payable_to": settings["payable_to"] or settings["utility_name"],
        "remit_to_name": settings["remit_to_name"],
        "remit_to_address_line1": settings["remit_to_address_line1"],
        "remit_to_address_line2": settings["remit_to_address_line2"],
        "promo_notice": settings["promo_notice"],
        "late_penalty_pct": settings["late_penalty_pct"],
        "late_fee_label": late_fee_label(settings),
        "customer_name": customer_name,
        **checked.address,
        "billing_date": billing_date,
        "due_date": due_date,
        "account_number": account_number,
        "billing_cycle": cycle,
        "service_address": service_addr,
        "service_period": service_period,
        "previous_balance_display": calc["previous_balance_display"],
        "payments_display": calc["payments_display"],
        "adjustments_display": calc["adjustments_display"],
        "meter_readings": _imported_meter_rows(row, checked),
        "total_consumption_display": total_cons_display,
        "after_due_date_amount": calc["after_due_date_amount"],
        **credit_note(calc["credit_left_cents"]),
        **({"undated_usage": checked.usage.undated} if checked.usage.undated else {}),
        **rates_note(calc),
    }


def _save_imported_bill(conn: Conn, row: dict, checked: _ImportRow, settings: dict, batch_id: str, username: str) -> tuple[dict, int]:
    """Add the statement and roll the account's earlier unpaid ones into it. Staff release its email later."""
    calc, account_number, due_date = checked.calc, checked.account_number, checked.due_date
    customer_name, customer_email = checked.customer_name, checked.customer_email
    period = service_period(row.get("service_period_from"), row.get("service_period_to"))
    service_addr = row.get("service_address") or row.get("mailing_address_line1", "")
    statement_meta = _imported_statement_meta(row, checked, settings, period)

    ref = f"UTIL-{uuid.uuid4().hex[:8].upper()}"
    br = insert_bill(
        conn,
        {
            "reference_number": ref,
            "bill_type": "utility",
            "account_number": account_number,
            "payer_name": customer_name,
            "payer_email": customer_email,
            "service_address": service_addr,
            "description": statement_description(period),
            "amount_due_cents": calc["total_due_cents"],
            "due_date": day_from(due_date),
            "line_items": Jsonb(calc["line_items"]),
            "gl_account_code": settings["gl_account_code"],
            "statement_meta": Jsonb(statement_meta),
            "batch_id": batch_id,
            "notice_held": waits_for_release(customer_email, calc["total_due_cents"]),
            "created_by": username,
        },
        _BILL_COLS,
    )
    replaced = roll_over_earlier_statements(
        conn, br, balance_cents=checked.owed_before, credit_left_cents=calc["credit_left_cents"], off_cents=checked.off
    )
    return row_to_bill(br, include_private=True), len(replaced)


def _save_imported_account(conn: Conn, row: dict, checked: _ImportRow, settings: dict) -> bool:
    """Create or update the account the statement belongs to. True when it was created."""
    calc, account_number, cur_read = checked.calc, checked.account_number, checked.cur_read
    customer_name, customer_email = checked.customer_name, checked.customer_email
    service_addr = row.get("service_address") or row.get("mailing_address_line1", "")
    cycle = row.get("billing_cycle") or "1"
    meter_id = row.get("meter_id", "")
    saved = returned_row(conn.execute(
        "INSERT INTO utility_accounts "
        "(account_number, customer_name, customer_email, mailing_address_line1, mailing_address_line2, "
        "mailing_city, mailing_state, mailing_zip, "
        "service_address, billing_cycle, meter_id, last_read_date, last_read_value, previous_balance_cents, gl_account_code, outside_city) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
        "ON CONFLICT (UPPER(account_number)) DO UPDATE SET "
        "customer_name=EXCLUDED.customer_name, "
        "customer_email=COALESCE(NULLIF(EXCLUDED.customer_email, ''), utility_accounts.customer_email), "
        "mailing_address_line1=COALESCE(NULLIF(EXCLUDED.mailing_address_line1, ''), utility_accounts.mailing_address_line1), "
        "mailing_address_line2=COALESCE(NULLIF(EXCLUDED.mailing_address_line2, ''), utility_accounts.mailing_address_line2), "
        "mailing_city=COALESCE(NULLIF(EXCLUDED.mailing_city, ''), utility_accounts.mailing_city), "
        "mailing_state=COALESCE(NULLIF(EXCLUDED.mailing_state, ''), utility_accounts.mailing_state), "
        "mailing_zip=COALESCE(NULLIF(EXCLUDED.mailing_zip, ''), utility_accounts.mailing_zip), "
        "service_address=COALESCE(NULLIF(EXCLUDED.service_address, ''), utility_accounts.service_address), "
        "meter_id=COALESCE(NULLIF(EXCLUDED.meter_id, ''), utility_accounts.meter_id), "
        "last_read_date=EXCLUDED.last_read_date, last_read_value=EXCLUDED.last_read_value, "
        "previous_balance_cents=EXCLUDED.previous_balance_cents, outside_city=EXCLUDED.outside_city, updated_at=now() "
        "RETURNING id, (xmax = 0) AS created",
        (
            account_number,
            customer_name,
            customer_email,
            *checked.address.values(),
            service_addr,
            cycle,
            meter_id,
            day_from(checked.read_on),
            cur_read,
            calc["total_due_cents"] - calc["credit_left_cents"],
            settings["gl_account_code"],
            calc["outside_city"],
        ),
    ))
    give_bills_their_account(conn, {saved["id"]: account_number})
    return saved["created"]


def _ask_before_billing(bills: list[dict], new_accounts: int, rolled_over: int) -> None:
    """Statements made from a file can only be deleted one by one, and those that they replace stay closed."""
    if not bills:
        return
    total = sum(read_cents(bill["amount_due"]) or 0 for bill in bills)
    ask_first(
        "import_statements",
        f"Create {counted(len(bills), 'statement')} from this file?",
        because=[
            f"{'It is' if len(bills) == 1 else 'They add up to'} {format_cents(total)}.",
            f"{counted(new_accounts, 'new account')} will be added." if new_accounts else "",
            f"{counted(rolled_over, 'earlier statement')} not paid in full will be closed, and what is owed carried over." if rolled_over else "",
            "This cannot be undone as a whole. Nobody is emailed yet.",
        ],
        button="Create statements",
    )


def _save_utility_import(raw_bytes: bytes, username: str) -> dict:
    """Import every acceptable row in one transaction. The others are reported back.

    A rate of $0 for something used is wrong for the whole file, so then nothing is imported.
    """
    rows = read_csv_upload(raw_bytes)
    account_numbers = [row.get("account_number") for row in rows]
    batch_id = f"BATCH-{uuid.uuid4().hex[:8].upper()}"
    created_bills: list[dict] = []
    new_accounts: list[str] = []
    errors: list[dict] = []
    notes: list[dict] = []
    rolled_over = 0

    with pool.connection() as conn:
        conn.execute("INSERT INTO utility_billing_settings (id) VALUES (1) ON CONFLICT (id) DO NOTHING")
        sr = conn.execute(sql.SQL("SELECT {} FROM utility_billing_settings WHERE id = 1").format(sql.SQL(_SETTINGS_COLS))).fetchone()
        settings = row_to_settings(sr)
        with conn.transaction():
            # One upload at a time: an account that this file adds is not there yet to be locked.
            conn.execute("SELECT pg_advisory_xact_lock(hashtext(current_schema() || ':utility_import'))")
            lock_utility_accounts(conn, account_numbers)
            billed = BilledUsage(conn, account_numbers)
            for row_num, row in enumerate(rows, start=2):
                try:
                    checked = _check_utility_row(conn, row, settings, billed)
                except _RowProblem as problem:
                    account_number = row.get("account_number", "").strip().upper()
                    errors.append({"row": row_num, "account_number": account_number, "error": str(problem)})
                    continue
                except ZeroRate as exc:
                    raise HTTPException(status_code=400, detail=f"Nothing was billed. {exc} Then upload the file again.") from None
                is_new = _save_imported_account(conn, row, checked, settings)  # first, so that the bill can name it
                bill, replaced = _save_imported_bill(conn, row, checked, settings, batch_id, username)
                rolled_over += replaced
                created_bills.append(bill)
                if checked.note:
                    notes.append({"row": row_num, "account_number": checked.account_number, "error": checked.note})
                billed.add(checked.account_number, bill["reference_number"], checked.usage)
                if is_new:
                    new_accounts.append(checked.account_number)
                if checked.moved:
                    side = (OUTSIDE if checked.calc["outside_city"] else INSIDE).lower()
                    record_audit(
                        username, "utilities.update_account", "utility_accounts", checked.account_number,
                        f"Import {batch_id}: utility account {checked.account_number} is now {side}", conn=conn,
                    )
            _ask_before_billing(created_bills, len(new_accounts), rolled_over)
            added = f"; created {counted(len(new_accounts), 'new account')}" if new_accounts else ""
            record_audit(
                username, "utilities.import_csv", "utility_batch", batch_id,
                f"Imported {len(created_bills)} utility statements in {batch_id}{added}", conn=conn,
            )

    return {
        "batch_id": batch_id,
        "created_count": len(created_bills),
        "new_accounts": new_accounts,
        "errors": errors,
        "notes": notes,
        "bills": created_bills,
        "pdf_url": f"/api/utilities/batches/{batch_id}/statements.pdf",
    }


@router.post("/import-csv", status_code=201, response_model=CsvBatchResultOut, response_model_exclude_unset=True)
async def import_utility_csv(
    file: UploadFile = File(...),
    user: dict = Depends(require_utilities_staff),
):
    require_not_demo_mode("Importing utility billing CSV")
    raw_bytes = await read_upload(file, SPREADSHEET)

    # audit-exempt: _save_utility_import calls record_audit()
    return await run_in_threadpool(_save_utility_import, raw_bytes, user["username"])
