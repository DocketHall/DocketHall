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

"""The SQL for late fees, reminders and the settings of their daily run."""
from __future__ import annotations

import json
from collections.abc import Iterable
from datetime import date

from psycopg import sql

from ..rows import Conn, Row, returned_row
from .bill_queries import BILL_COLS, NOT_SENT_YET


def _past_due(kinds: Iterable[str], cutoff: date, *, mail_on: bool, not_sent: bool = False) -> tuple[sql.Composable, tuple]:
    """The bills that a late fee or a reminder can be about: the condition of a query, and its values.

    `not_sent` gives those that are left alone instead, because their customers have not been told what they owe.
    While outgoing email is not set up nobody can email them, so they count as sent, as for a customer without an address.
    """
    held = NOT_SENT_YET if mail_on else "FALSE"
    return sql.SQL(
        "payment_status IN ('unpaid', 'partial') "
        "AND due_date < %s AND bill_type = ANY(%s) "
        "AND dispute_status NOT IN ('contested', 'dismissed', 'waived') AND "
        + ("" if not_sent else "NOT ") + f"({held}) "
    ), (cutoff, sorted(kinds))


def _overdue(kinds: Iterable[str], cutoff: date, *, mail_on: bool, not_sent: bool = False) -> tuple[sql.Composable, tuple]:
    """The bills that a late fee is due on: the end of a query, and its values."""
    past_due, params = _past_due(kinds, cutoff, mail_on=mail_on, not_sent=not_sent)
    return sql.SQL("FROM municipal_bills WHERE late_fee_applied = FALSE AND {}").format(past_due), params


def overdue_bills(conn: Conn, kinds: Iterable[str], cutoff: date, *, mail_on: bool) -> list[Row]:
    """The bills of these types, due before `cutoff`, that a late fee is due on."""
    overdue, params = _overdue(kinds, cutoff, mail_on=mail_on)
    return conn.execute(sql.SQL("SELECT {} {}").format(sql.SQL(BILL_COLS), overdue), params).fetchall()


def lock_overdue_bills(conn: Conn, kinds: Iterable[str], cutoff: date, *, mail_on: bool) -> list[Row]:
    """The same, locked, without those that somebody else has locked. Lock the utility accounts first."""
    overdue, params = _overdue(kinds, cutoff, mail_on=mail_on)
    return conn.execute(sql.SQL("SELECT {} {} FOR UPDATE SKIP LOCKED").format(sql.SQL(BILL_COLS), overdue), params).fetchall()


def count_not_sent(conn: Conn, kinds: Iterable[str], cutoff: date, *, mail_on: bool) -> int:
    """How many overdue bills get no late fee, because their customers were not told of them."""
    overdue, params = _overdue(kinds, cutoff, mail_on=mail_on, not_sent=True)
    return returned_row(conn.execute(sql.SQL("SELECT count(*) AS n {}").format(overdue), params))["n"]


def overdue_accounts(conn: Conn, kinds: Iterable[str], cutoff: date, *, mail_on: bool) -> list[str]:
    """The utility accounts with a bill that a late fee is due on."""
    overdue, params = _overdue(kinds, cutoff, mail_on=mail_on)
    rows = conn.execute(sql.SQL("SELECT DISTINCT account_number {} AND bill_type = 'utility'").format(overdue), params).fetchall()
    return [row["account_number"] for row in rows]


def bills_to_remind(conn: Conn, kinds: Iterable[str], cutoff: date, reminded_by: date, *, mail_on: bool) -> list[Row]:
    """The bills due before `cutoff` whose last reminder was on `reminded_by` or earlier, locked."""
    past_due, params = _past_due(kinds, cutoff, mail_on=mail_on)
    return conn.execute(
        sql.SQL(
            "SELECT {} FROM municipal_bills WHERE {} "
            "AND COALESCE(statement_meta->>'last_delinquency_notice_date', '') <= %s "
            "FOR UPDATE SKIP LOCKED"
        ).format(sql.SQL(BILL_COLS), past_due),
        (*params, reminded_by.isoformat()),
    ).fetchall()


def charge_fee(conn: Conn, bill_id: int, *, due_cents: int, line_items: list[dict]) -> bool:
    """Save a bill with its late fee. False if it has one already or is no longer open."""
    return conn.execute(
        "UPDATE municipal_bills SET amount_due_cents = %s, line_items = %s::jsonb, late_fee_applied = TRUE, updated_at = now() "
        "WHERE id = %s AND late_fee_applied = FALSE AND payment_status IN ('unpaid', 'partial') RETURNING id",
        (due_cents, json.dumps(line_items), bill_id),
    ).fetchone() is not None


def mark_reminded(conn: Conn, bill_id: int, day: date) -> None:
    conn.execute(
        "UPDATE municipal_bills SET statement_meta = "
        "CASE WHEN jsonb_typeof(statement_meta) = 'object' THEN statement_meta ELSE '{}'::jsonb END || %s::jsonb, "
        "updated_at = now() WHERE id = %s",
        (json.dumps({"last_delinquency_notice_date": day.isoformat()}), bill_id),
    )


def automation_settings(conn: Conn) -> Row | None:
    return conn.execute(
        "SELECT auto_late_fees_enabled, grace_days, flat_fee_cents, percent_fee, delinquency_notice_days, send_emails "
        "FROM billing_automation_settings WHERE id = 1"
    ).fetchone()


def save_automation_settings(
    conn: Conn, *, auto_late_fees_enabled: bool, grace_days: int, flat_fee_cents: int, percent_fee: float,
    delinquency_notice_days: int, send_emails: bool,
) -> None:
    conn.execute(
        "INSERT INTO billing_automation_settings "
        "(id, auto_late_fees_enabled, grace_days, flat_fee_cents, percent_fee, delinquency_notice_days, send_emails, updated_at) "
        "VALUES (1, %s, %s, %s, %s, %s, %s, now()) "
        "ON CONFLICT (id) DO UPDATE SET "
        "auto_late_fees_enabled = EXCLUDED.auto_late_fees_enabled, "
        "grace_days = EXCLUDED.grace_days, "
        "flat_fee_cents = EXCLUDED.flat_fee_cents, "
        "percent_fee = EXCLUDED.percent_fee, "
        "delinquency_notice_days = EXCLUDED.delinquency_notice_days, "
        "send_emails = EXCLUDED.send_emails, "
        "updated_at = now()",
        (auto_late_fees_enabled, grace_days, flat_fee_cents, percent_fee, delinquency_notice_days, send_emails),
    )
