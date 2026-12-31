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

"""The SQL behind accounts, settings, imports, statements, batches and late fees. The rules are beside the routes."""
from __future__ import annotations

from datetime import date

from psycopg import sql

from ...payments.bill_queries import BILL_COLS as _BILL_COLS
from ...payments.bill_queries import TO_BE_EMAILED, find_bills
from ...db.rows import Conn, Row, require_row, returned_row
from ...saving.writes import NOW, insert_row, update_row
from .balances import find_account
from .common import _ACCOUNT_COLS, _SETTINGS_COLS, row_to_account, row_to_settings


# Statements whose customer is still to be emailed. One that was paid or replaced meanwhile needs no email.
_TO_RELEASE = f"{TO_BE_EMAILED} AND payment_status IN ('unpaid', 'partial')"


def _add_missing_settings(conn: Conn) -> None:
    conn.execute("INSERT INTO utility_billing_settings (id) VALUES (1) ON CONFLICT (id) DO NOTHING")


def billing_settings(conn: Conn) -> Row:
    """The city's billing settings, added with their defaults if they are missing."""
    _add_missing_settings(conn)
    return returned_row(conn.execute(
        sql.SQL("SELECT {} FROM utility_billing_settings WHERE id = 1").format(sql.SQL(_SETTINGS_COLS))
    ))


def update_billing_settings(conn: Conn, changes: dict) -> Row:
    _add_missing_settings(conn)
    return require_row(update_row(
        conn, "utility_billing_settings", {**changes, "updated_at": NOW}, {"id": 1}, _SETTINGS_COLS,
        logged=("utility_settings", 1), shown=row_to_settings,
    ))


# ------------------------------------------------------------------ accounts


def accounts_page(conn: Conn, *, limit: int, offset: int) -> list[Row]:
    return conn.execute(
        sql.SQL("SELECT {} FROM utility_accounts ORDER BY account_number ASC, id ASC LIMIT %s OFFSET %s").format(sql.SQL(_ACCOUNT_COLS)),
        (limit, offset),
    ).fetchall()


def locked_account(conn: Conn, account_id: int) -> Row | None:
    return conn.execute(
        sql.SQL("SELECT {} FROM utility_accounts WHERE id = %s FOR UPDATE").format(sql.SQL(_ACCOUNT_COLS)),
        (account_id,),
    ).fetchone()


def account_numbered(conn: Conn, account_number: str) -> int | None:
    return find_account(conn, account_number)


def is_outside_city(conn: Conn, account_number: str) -> bool:
    """Where the account with this number is. False when there is none."""
    row = conn.execute("SELECT outside_city FROM utility_accounts WHERE UPPER(account_number) = UPPER(%s)", (account_number,)).fetchone()
    return bool(row and row["outside_city"])


def update_account(conn: Conn, account_id: int, changes: dict) -> None:
    update_row(conn, "utility_accounts", {**changes, "updated_at": NOW}, {"id": account_id})


def edit_account(conn: Conn, account_id: int, changes: dict) -> Row | None:
    """Save what somebody changed on the form, and ask first if that replaces what somebody else wrote meanwhile."""
    return update_row(
        conn, "utility_accounts", {**changes, "updated_at": NOW}, {"id": account_id}, _ACCOUNT_COLS, shown=row_to_account
    )


def lock_side_of_city(conn: Conn, account_id: int) -> Row | None:
    return conn.execute("SELECT outside_city FROM utility_accounts WHERE id = %s FOR UPDATE", (account_id,)).fetchone()


def lock_account_to_delete(conn: Conn, account_id: int) -> Row | None:
    return conn.execute(
        "SELECT account_number, tax_certified_year, previous_balance_cents FROM utility_accounts WHERE id = %s FOR UPDATE",
        (account_id,),
    ).fetchone()


def has_open_bill(conn: Conn, account_id: int) -> bool:
    return conn.execute(
        "SELECT 1 FROM municipal_bills "
        "WHERE utility_account_id = %s AND payment_status IN ('unpaid', 'partial') LIMIT 1",
        (account_id,),
    ).fetchone() is not None


def delete_account(conn: Conn, account_id: int) -> None:
    conn.execute("DELETE FROM utility_accounts WHERE id = %s", (account_id,))


def insert_account(conn: Conn, values: dict) -> Row:
    return insert_row(conn, "utility_accounts", values, _ACCOUNT_COLS)


def close_with_final_reading(conn: Conn, account_id: int, reading: float, read_on: date | None) -> None:
    conn.execute(
        "UPDATE utility_accounts SET status = 'closed', closed_at = now(), "
        "last_read_value = %s, last_read_date = %s, updated_at = now() WHERE id = %s",
        (reading, read_on, account_id),
    )


def close_account(conn: Conn, account_id: int) -> None:
    conn.execute(
        "UPDATE utility_accounts SET status = 'closed', closed_at = now(), updated_at = now() WHERE id = %s",
        (account_id,),
    )


def lock_applications_of(conn: Conn, user_id: int) -> None:
    """One application at a time from this user, so that two at once cannot both pass the limit."""
    conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"util_app_user:{user_id}",))


def waiting_applications(conn: Conn, user_id: int, address: str) -> Row:
    """How many applications of this user wait, in `total` and `at_address`."""
    return returned_row(conn.execute(
        "SELECT COUNT(*) AS total, COUNT(*) FILTER (WHERE LOWER(service_address) = LOWER(%s)) AS at_address "
        "FROM utility_accounts WHERE status = 'pending' AND applicant_user_id = %s",
        (address, user_id),
    ))


def lock_active_account_at(conn: Conn, account_id: int, meter_id: str, service_address: str) -> Row | None:
    """The newest other active account with this meter or at this address."""
    return conn.execute(
        "SELECT id, last_read_value, last_read_date, meter_id, previous_balance_cents, account_number, customer_name, service_address, outside_city "
        "FROM utility_accounts "
        "WHERE id <> %s AND status = 'active' "
        "AND ((%s <> '' AND meter_id = %s) OR (%s <> '' AND LOWER(service_address) = LOWER(%s))) "
        "ORDER BY id DESC LIMIT 1 FOR UPDATE",
        (account_id, meter_id, meter_id, service_address, service_address),
    ).fetchone()


def activate_account(
    conn: Conn, account_id: int, *, prior_id: int | None, reading: float | None, read_on: date | None, meter_id: str, outside_city: bool,
) -> Row:
    """Open an account that was applied for, with what it takes over from the prior account, if there was one."""
    return returned_row(conn.execute(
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
        (prior_id, reading, read_on, meter_id, meter_id, outside_city, account_id),
    ))


# ------------------------------------------------------------------ imports


def lock_imports(conn: Conn) -> None:
    """One upload at a time: an account that a file adds is not there yet to be locked."""
    conn.execute("SELECT pg_advisory_xact_lock(hashtext(current_schema() || ':utility_import'))")


def balance_of_account_numbered(conn: Conn, account_number: str) -> int | None:
    """In cents. None when there is no such account."""
    row = conn.execute(
        "SELECT previous_balance_cents FROM utility_accounts WHERE UPPER(account_number) = UPPER(%s)",
        (account_number,),
    ).fetchone()
    return row["previous_balance_cents"] if row else None


def save_imported_account(conn: Conn, values: dict) -> Row:
    """Add the account, or update the one with this number. Gives its `id`, and in `created` whether it was added.

    A blank keeps the email, addresses and meter that are stored.
    """
    return returned_row(conn.execute(
        "INSERT INTO utility_accounts "
        "(account_number, customer_name, customer_email, mailing_address_line1, mailing_address_line2, "
        "mailing_city, mailing_state, mailing_zip, "
        "service_address, billing_cycle, meter_id, last_read_date, last_read_value, previous_balance_cents, gl_account_code, outside_city) "
        "VALUES (%(account_number)s, %(customer_name)s, %(customer_email)s, %(mailing_address_line1)s, %(mailing_address_line2)s, "
        "%(mailing_city)s, %(mailing_state)s, %(mailing_zip)s, "
        "%(service_address)s, %(billing_cycle)s, %(meter_id)s, %(last_read_date)s, %(last_read_value)s, %(previous_balance_cents)s, "
        "%(gl_account_code)s, %(outside_city)s) "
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
        values,
    ))


# ------------------------------------------------------------------ statements


def newest_batches(conn: Conn) -> list[Row]:
    return conn.execute(
        "SELECT batch_id, "
        "COUNT(*) AS bill_count, "
        "COUNT(*) FILTER (WHERE payment_status = 'paid') AS paid_count, "
        f"COUNT(*) FILTER (WHERE {_TO_RELEASE}) AS held_count, "
        "MIN(created_at) AS created_at, "
        "MAX(statement_meta->>'billing_date') AS billing_date "
        "FROM municipal_bills JOIN utility_statements ON bill_id = id "
        "WHERE bill_type = 'utility' AND batch_id <> '' GROUP BY batch_id "
        "ORDER BY MIN(created_at) DESC LIMIT 25"
    ).fetchall()


def lock_held_statements(conn: Conn, batch_id: str, bill_id: int | None) -> list[Row]:
    """Those of a batch, or the one with this id, that are still to be emailed."""
    return conn.execute(
        sql.SQL(
            "SELECT {} FROM municipal_bills WHERE bill_type = 'utility' AND {} "
            "AND (id = %s OR (%s <> '' AND id IN (SELECT bill_id FROM utility_statements WHERE batch_id = %s))) ORDER BY id FOR UPDATE"
        ).format(sql.SQL(_BILL_COLS), sql.SQL(_TO_RELEASE)),
        (bill_id, batch_id, batch_id),
    ).fetchall()


def search_statements(conn: Conn, text: str, payment_status: str, limit: int) -> list[Row]:
    """The newest utility bills. ``text`` is looked for in the number, the account, the customer and the address."""
    searched = ("reference_number", "account_number", "payer_name", "service_address")
    return find_bills(conn, ["utility"], text=text, searched=searched, payment_status=payment_status, limit=limit)


def statements_in_batch(conn: Conn, batch_id: str, limit: int, offset: int) -> list[Row]:
    return conn.execute(
        sql.SQL(
            "SELECT {} FROM municipal_bills "
            "WHERE bill_type = 'utility' AND id IN (SELECT bill_id FROM utility_statements WHERE batch_id = %s) "
            "ORDER BY id ASC LIMIT %s OFFSET %s"
        ).format(sql.SQL(_BILL_COLS)),
        (batch_id, limit, offset),
    ).fetchall()


def every_statement_in_batch(conn: Conn, batch_id: str) -> list[Row]:
    return conn.execute(
        sql.SQL(
            "SELECT {} FROM municipal_bills "
            "WHERE bill_type = 'utility' AND id IN (SELECT bill_id FROM utility_statements WHERE batch_id = %s) "
            "ORDER BY id ASC"
        ).format(sql.SQL(_BILL_COLS)),
        (batch_id,),
    ).fetchall()


def mailing_address_for_bill(conn: Conn, bill_id: int) -> Row | None:
    """Where the account of this bill gets its mail, and whether it wants none."""
    return conn.execute(
        "SELECT mailing_address_line1, mailing_address_line2, mailing_city, mailing_state, mailing_zip, paperless_only "
        "FROM utility_accounts WHERE id = (SELECT utility_account_id FROM municipal_bills WHERE id = %s)",
        (bill_id,),
    ).fetchone()
