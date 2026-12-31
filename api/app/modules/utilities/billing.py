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

"""Utility bills, statement batches and late fees."""

import uuid
from decimal import Decimal
from typing import NamedTuple

from fastapi import HTTPException
from psycopg.types.json import Jsonb

from ...values.dates import date_text, day_from, iso_date, require_order
from ...messages import mail
from ...saving.ask_first import ask_first
from ...audit import record_audit
from ...db import pool
from ...values.money import format_cents, to_cents
from ...registry.payable import LateFeeRule
from ...payments import late_fees
from ...pdf_accessibility.status import other_format_html
from ...payments.bill_emails import email_new_bill, is_past_due, waits_for_release
from ...payments.bill_fields import row_to_bill
from ...payments.bill_pdfs import online_pay_base
from ...payments.bill_queries import BILL_COLS as _BILL_COLS
from ...payments.bill_status import owed_cents
from ...payments.bill_queries import insert_bill, mark_released
from ...payments.carried_debt import roll_over_earlier_statements
from ...db.rows import Conn, Row
from . import queries
from .statement_pdfs import render_utility_batch_pdf
from .balances import BACKWARDS_READING, dropped_balance_message, drops_balance
from .common import to_decimal, row_to_account, row_to_settings
from .models import GenerateBillIn, MeterReadingIn
from .billed_periods import service_period, statement_description
from .rates import LineItemOverrideIn, late_fee_label, late_fee_on, RatesMissing, calculate_utility_charges, credit_note, line_items_total, off_typed, rates_note, use_credit
from ...text.words import counted


# ------------------------------------------------------------------ one statement


class _Customer(NamedTuple):
    """Who a statement is for: what was typed, or else what the account says."""

    account_number: str
    name: str
    email: str
    mailing_address_line1: str
    mailing_address_line2: str
    service_address: str
    billing_cycle: str
    gl_account_code: str


class _Usage(NamedTuple):
    meter_rows: list[dict]
    total: float


class _Charges(NamedTuple):
    line_items: list[dict]
    total_due_cents: int
    after_due_cents: int
    credit_left_cents: int  # that the charges did not use up
    calculated: dict  # by the rate schedule


def _load_account(conn: Conn, body: GenerateBillIn) -> dict | None:
    """The account, chosen or named by its number alone, locked until the statement is saved. None for a number without one."""
    account_id = body.account_id if body.account_id is not None else queries.account_numbered(conn, body.account_number)
    if account_id is None:
        return None
    row = queries.locked_account(conn, account_id)
    if not row:
        raise HTTPException(status_code=404, detail="Utility account not found")
    return row_to_account(row)


def _customer(body: GenerateBillIn, account: dict | None, settings: dict) -> _Customer:
    def typed_or_stored(typed: str, column: str, without_account: str = "") -> str:
        return typed.strip() or (account[column] if account else without_account)

    customer = _Customer(
        account_number=typed_or_stored(body.account_number, "account_number").upper(),
        name=typed_or_stored(body.customer_name, "customer_name"),
        email=typed_or_stored(body.customer_email, "customer_email"),
        mailing_address_line1=typed_or_stored(body.mailing_address_line1, "mailing_address_line1"),
        mailing_address_line2=typed_or_stored(body.mailing_address_line2, "mailing_address_line2"),
        service_address=typed_or_stored(body.service_address, "service_address"),
        billing_cycle=typed_or_stored(body.billing_cycle, "billing_cycle", "1"),
        gl_account_code=typed_or_stored(body.gl_account_code, "gl_account_code") or settings["gl_account_code"],
    )
    if not customer.account_number or not customer.name:
        raise HTTPException(status_code=400, detail="account_number and customer_name are required")
    if account and customer.account_number != account["account_number"].strip().upper():
        # The statement closes the open bills of its account number, but carries the balance of the chosen account.
        raise HTTPException(status_code=400, detail="account_number is not the number of the chosen account")
    return customer


def _shown(number: float | Decimal) -> str:
    """"1,234" or "1,234.5"."""
    return f"{int(number):,}" if number == int(number) else f"{number:,}"


def _consumption(reading: MeterReadingIn) -> Decimal:
    if reading.consumption is not None:
        return to_decimal(reading.consumption)
    return max(Decimal("0"), to_decimal(reading.cur_read) - to_decimal(reading.prev_read))


def _usage(body: GenerateBillIn) -> _Usage:
    """The meter readings as the statement shows them, and the usage to charge for."""
    meter_rows = []
    total = Decimal("0")
    for reading in body.meter_readings:
        if reading.cur_read < reading.prev_read and reading.consumption is None and body.total_consumption is None:
            raise HTTPException(
                status_code=400,
                detail=f"{BACKWARDS_READING} For a replaced or rolled-over meter, enter the usage as the consumption.",
            )
        used = _consumption(reading)
        read_on = date_text(reading.cur_date, "Enter the date of the reading as YYYY-MM-DD")
        total += used
        meter_rows.append({
            "meter_id": reading.meter_id,
            "prev_date": reading.prev_date,
            "cur_date": read_on,
            "prev_read": reading.prev_read,
            "cur_read": reading.cur_read,
            "prev_read_display": _shown(reading.prev_read),
            "cur_read_display": _shown(reading.cur_read),
            "consumption": float(used),
            "consumption_display": _shown(used),
        })
    return _Usage(meter_rows, float(total if body.total_consumption is None else body.total_consumption))


def _balance_brought_forward(body: GenerateBillIn, account: dict | None) -> int:
    """The cents of the balance typed, or else of what the account owes. Below zero is a credit."""
    typed = to_cents(body.previous_balance)
    if account and typed == 0:
        return account["previous_balance_cents"]
    if account and drops_balance(typed, account["previous_balance_cents"]):
        raise HTTPException(status_code=400, detail=dropped_balance_message(typed, account["previous_balance_cents"]))
    return typed


def _refuse_less_than_nothing(total_due_cents: int) -> None:
    if total_due_cents < 0:
        raise HTTPException(status_code=400, detail="Calculated total due cannot be negative")


def _charges(body: GenerateBillIn, account: dict | None, settings: dict, consumption: float, *, outside_city: bool) -> _Charges:
    """What is owed, from the rate schedule or from the line items typed in its place."""
    previous_balance = _balance_brought_forward(body, account)
    payments, adjustments = to_cents(body.payments), to_cents(body.adjustments)
    try:
        calculated = calculate_utility_charges(
            settings,
            # Typed charges use no rates, so they do not need the outside ones to be entered.
            outside_city=outside_city and body.line_items_override is None,
            water_consumption=consumption,
            sewer_consumption=body.sewer_consumption,
            previous_balance_cents=previous_balance,
            payments_cents=payments,
            adjustments_cents=adjustments,
            rates_used=body.line_items_override is None,
        )
    except RatesMissing as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    if body.line_items_override is not None:
        carried = previous_balance - payments + adjustments
        return _typed_charges(body.line_items_override, carried, previous_balance, settings, calculated)
    total_due = calculated["total_due_cents"]
    _refuse_less_than_nothing(total_due)
    return _Charges(
        calculated["line_items"], total_due, total_due + late_fee_on(settings, total_due), calculated["credit_left_cents"], calculated,
    )


def _typed_charges(
    typed: list[LineItemOverrideIn], carried: int, previous_balance: int, settings: dict, calculated: dict
) -> _Charges:
    line_items = [item.model_dump() for item in typed]
    total_due, credit_left = use_credit(carried + line_items_total(line_items), previous_balance)
    _refuse_less_than_nothing(total_due)
    return _Charges(line_items, total_due, total_due + late_fee_on(settings, total_due), credit_left, calculated)


def _city_details(settings: dict) -> dict:
    """What the statement says about the city, kept as it is now."""
    copied = (
        "utility_name", "utility_address_line1", "utility_address_line2", "billing_phone", "water_emergency_phone",
        "sewer_emergency_phone", "remit_to_name", "remit_to_address_line1", "remit_to_address_line2", "promo_notice",
        "late_penalty_pct",
    )
    return {
        **{key: settings[key] for key in copied},
        "payable_to": settings["payable_to"] or settings["utility_name"],
        "late_fee_label": late_fee_label(settings),
    }


def _customer_details(customer: _Customer, account: dict | None) -> dict:
    return {
        "customer_name": customer.name,
        "mailing_address_line1": customer.mailing_address_line1,
        "mailing_address_line2": customer.mailing_address_line2,
        "mailing_city": account["mailing_city"] if account else "",
        "mailing_state": account["mailing_state"] if account else "",
        "mailing_zip": account["mailing_zip"] if account else "",
        "paperless_only": account["paperless_only"] if account else False,
        "account_number": customer.account_number,
        "billing_cycle": customer.billing_cycle,
        "service_address": customer.service_address,
    }


def _service_period(body: GenerateBillIn) -> str:
    start, end = (
        date_text(getattr(body, field), field=field) for field in ("service_period_from", "service_period_to")
    )
    require_order(start, end, "The service period ends before it starts", "service_period_to")
    return service_period(start, end)


def _insert_statement(conn: Conn, customer: _Customer, charges: _Charges, statement_meta: dict, username: str) -> Row:
    return insert_bill(
        conn,
        {
            "reference_number": f"UTIL-{uuid.uuid4().hex[:8].upper()}",
            "bill_type": "utility",
            "account_number": customer.account_number,
            "payer_name": customer.name,
            "payer_email": customer.email,
            "service_address": customer.service_address,
            "description": statement_description(statement_meta["service_period"]),
            "amount_due_cents": charges.total_due_cents,
            "due_date": day_from(statement_meta["due_date"]),
            "line_items": Jsonb(charges.line_items),
            "gl_account_code": customer.gl_account_code,
            "statement_meta": Jsonb(statement_meta),
            "notice_held": waits_for_release(customer.email, charges.total_due_cents),
            "created_by": username,
        },
        _BILL_COLS,
    )


def _carry_forward_on_account(conn: Conn, account: dict, bill: Row, credit_left: int, off: int, meter_rows: list[dict]) -> None:
    """Close the account's earlier statements, and keep the new balance and reading for the next one."""
    replaced = roll_over_earlier_statements(
        conn, bill, balance_cents=account["previous_balance_cents"], credit_left_cents=credit_left, off_cents=off
    )
    if replaced:
        ask_first(
            "replace_statement",
            f"Replace {' and '.join(sorted(replaced))} with a new statement?",
            because=[
                f"Account {bill['account_number']} has not paid all of it. The new statement of "
                f"{format_cents(bill['amount_due_cents'])} carries that balance.",
                "To undo this, delete the new statement: the old one is then open again.",
            ],
            button="Create statement",
        )
    last = meter_rows[-1] if meter_rows else {}
    queries.update_account(conn, account["id"], {
        "last_read_date": day_from(last.get("cur_date") or account["last_read_date"]),
        "last_read_value": last.get("cur_read", account["last_read_value"]),
        "previous_balance_cents": bill["amount_due_cents"] - credit_left,
    })


def generate_statement(body: GenerateBillIn, username: str) -> dict:
    """Bill one customer. With an account, its balance is carried over and its open statements are closed.

    The customer is not emailed until staff release the statement.
    """
    try:
        due_date = iso_date(body.due_date)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid due_date; expected YYYY-MM-DD or MM/DD/YYYY") from exc
    with pool.connection() as conn, conn.transaction():
        settings = row_to_settings(queries.billing_settings(conn))
        account = _load_account(conn, body)
        customer = _customer(body, account, settings)
        usage = _usage(body)
        charges = _charges(body, account, settings, usage.total, outside_city=bool(account and account["outside_city"]))
        statement_meta = {
            **_city_details(settings),
            **_customer_details(customer, account),
            "billing_date": body.billing_date.strip(),
            "due_date": due_date,
            "service_period": _service_period(body),
            **{key: charges.calculated[key] for key in ("previous_balance_display", "payments_display", "adjustments_display")},
            "meter_readings": usage.meter_rows,
            "total_consumption_display": _shown(usage.total),
            "after_due_date_amount": format_cents(charges.after_due_cents),
            **credit_note(charges.credit_left_cents),
            **rates_note(charges.calculated),
        }
        bill = _insert_statement(conn, customer, charges, statement_meta, username)
        if account:
            off = off_typed(to_cents(body.payments), to_cents(body.adjustments))
            _carry_forward_on_account(conn, account, bill, charges.credit_left_cents, off, usage.meter_rows)
        shown = row_to_bill(bill, include_private=True)
        ref = shown["reference_number"]
        record_audit(username, "utilities.generate_bill", "municipal_bills", ref, f"Generated utility bill {ref} for {shown['account_number']} ({shown['amount_due']})", conn=conn)
    return shown


# ------------------------------------------------------------------ batches


def list_batches() -> list[dict]:
    with pool.connection() as conn:
        rows = queries.newest_batches(conn)
    return [
        {
            "batch_id": r["batch_id"],
            "bill_count": r["bill_count"],
            "paid_count": r["paid_count"],
            "held_count": r["held_count"],
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
            "billing_date": r["billing_date"] or "",
            "pdf_url": f"/api/utilities/batches/{r['batch_id']}/statements.pdf",
        }
        for r in rows
    ]


def release_statements(batch_id: str, bill_id: int | None, username: str) -> dict:
    """Email the customers of one batch, or of one bill, whose statements wait for it."""
    with pool.connection() as conn, conn.transaction():
        rows = queries.lock_held_statements(conn, batch_id, bill_id)
        if not rows:
            raise HTTPException(status_code=404, detail="No statements are waiting to be emailed. They were sent already, paid, or replaced by a newer one.")
        if not mail.is_set_up(conn):
            raise HTTPException(
                status_code=409, detail="Outgoing email is not set up, so nobody was emailed. An administrator can set it up under Email & Integrations."
            )
        past_due = sum(is_past_due(conn, r["due_date"]) for r in rows)
        if len(rows) > 1 or past_due:
            ask_first(
                "email_statements",
                f"Email {counted(len(rows), 'customer')} that their statement is ready?",
                because=[
                    f"These are the statements of batch {batch_id} that nobody was emailed about yet." if batch_id else "",
                    f"{counted(past_due, 'statement is', 'statements are')} past due already. Until the email goes out, no late fee or reminder follows." if past_due else "",
                    "An email cannot be taken back.",
                ],
                button="Email customers" if len(rows) > 1 else "Email customer",
            )
        emailed = sum(
            email_new_bill(
                conn, email=r["payer_email"], name=r["payer_name"], bill_type="utility", reference_number=r["reference_number"],
                amount_cents=owed_cents(r), description=r["description"],
                due_date=r["due_date"],
            )
            for r in rows
        )
        mark_released(conn, [r["id"] for r in rows])
        record_audit(
            username, "utilities.release_statements", "utility_batch" if batch_id else "municipal_bills", batch_id or str(bill_id),
            f"Emailed {counted(emailed, 'utility statement')} to customers", conn=conn,
        )
    return {"emailed": emailed}


def batch_pdf(batch_id: str, limit: int, offset: int) -> bytes:
    with pool.connection() as conn:
        rows = queries.statements_in_batch(conn, batch_id, limit, offset)
        other_format = other_format_html(conn)
        pay_page = online_pay_base(conn, "utility")
    if not rows:
        raise HTTPException(status_code=404, detail="No utility statements found for this batch")
    return render_utility_batch_pdf([row_to_bill(r, include_private=True) for r in rows], other_format, pay_page)


# ------------------------------------------------------------------ late fees


def late_fee_rule(conn: Conn) -> LateFeeRule:
    """The city's late fee for utility bills, as the statements print it."""
    settings = row_to_settings(queries.billing_settings(conn))
    mode = settings.get("late_fee_mode", "percent")
    return LateFeeRule(
        flat_cents=to_cents(settings["late_fee_flat"]) if mode in ("flat", "both") else 0,
        percent=float(settings.get("late_penalty_pct") or 0) if mode != "flat" else 0.0,
        grace_days=int(settings.get("late_fee_grace_days") or 0),
        combine=mode == "both",
    )


def apply_utility_late_fees(*, send_emails: bool, user: dict) -> dict:
    """Charge the city's late fee on overdue utility bills. The emails are saved with the fees."""
    with pool.connection() as conn, conn.transaction():
        return late_fees.charge_now(
            conn, "utility", late_fee_rule(conn), label="utility", send_emails=send_emails, username=user["username"],
        )
