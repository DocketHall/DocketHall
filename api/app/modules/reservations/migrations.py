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

"""Changes to the tables of this module since its first release."""
from __future__ import annotations

from collections.abc import Callable

from psycopg import sql

from ...audit import record_audit
from ...migrations import Migration
from ...values.money import format_cents, parse_fee_cents
from ...db.rows import Conn, Row
from ...text.stand_ins import SYSTEM
from . import booking_fees

_BOOKINGS = ("facility_reservations", "program_registrations")

_NEW_COLUMNS = """
ALTER TABLE reservable_facilities ADD COLUMN IF NOT EXISTS hour_rounding TEXT NOT NULL DEFAULT 'exact'
    CONSTRAINT reservable_facilities_hour_rounding_allowed CHECK (hour_rounding IN ('exact', 'up'));
ALTER TABLE facility_reservations ADD COLUMN IF NOT EXISTS fee_cents INTEGER NOT NULL DEFAULT 0
    CONSTRAINT facility_reservations_fee_cents_not_negative CHECK (fee_cents >= 0);
ALTER TABLE facility_reservations ADD COLUMN IF NOT EXISTS deposit_cents INTEGER NOT NULL DEFAULT 0
    CONSTRAINT facility_reservations_deposit_cents_not_negative CHECK (deposit_cents >= 0);
ALTER TABLE facility_reservations ADD COLUMN IF NOT EXISTS fee_note TEXT NOT NULL DEFAULT '';
ALTER TABLE recreation_programs ADD COLUMN IF NOT EXISTS fee_note TEXT NOT NULL DEFAULT '';
ALTER TABLE program_registrations ADD COLUMN IF NOT EXISTS fee_cents INTEGER NOT NULL DEFAULT 0
    CONSTRAINT program_registrations_fee_cents_not_negative CHECK (fee_cents >= 0);
ALTER TABLE program_registrations ADD COLUMN IF NOT EXISTS fee_note TEXT NOT NULL DEFAULT '';
"""


def _has_column(conn: Conn, table: str, column: str) -> bool:
    return conn.execute(
        "SELECT 1 FROM information_schema.columns WHERE table_schema = current_schema() AND table_name = %s AND column_name = %s",
        (table, column),
    ).fetchone() is not None


def _price(read: Callable[[str], str], stored: str) -> tuple[str, str]:
    """A price as it is stored now, and the words of one that cannot be read. That one keeps the amount it charged."""
    try:
        return read(stored.strip()), ""
    except ValueError:
        return format_cents(parse_fee_cents(stored)), stored.strip()


def _keep_words(conn: Conn, table: str, row: Row, column: str, words: str, now: str) -> None:
    record_audit(
        SYSTEM, "system.changed_unreadable_fee", table, row["id"],
        f"Changed {column} from '{words}' to '{now}', the amount it charged", conn=conn,
    )


def _facility_prices(conn: Conn) -> None:
    names = {"daily_fee": "Daily fee", "hourly_fee": "Hourly fee", "deposit_amount": "Deposit"}
    for row in conn.execute("SELECT id, daily_fee, hourly_fee, deposit_amount, rules FROM reservable_facilities ORDER BY id").fetchall():
        prices, rules = {}, [row["rules"]] if row["rules"] else []
        for column, read in booking_fees.FACILITY_PRICES.items():
            prices[column], words = _price(read, row[column])
            if words:
                rules.append(f"{names[column]}: {words}")
                _keep_words(conn, "reservable_facilities", row, column, words, prices[column])
        conn.execute(
            "UPDATE reservable_facilities SET daily_fee = %s, hourly_fee = %s, deposit_amount = %s, rules = %s WHERE id = %s",
            (prices["daily_fee"], prices["hourly_fee"], prices["deposit_amount"], "\n".join(rules), row["id"]),
        )


def _program_prices(conn: Conn) -> None:
    for row in conn.execute("SELECT id, fee_amount FROM recreation_programs ORDER BY id").fetchall():
        price, words = _price(booking_fees.PROGRAM_PRICES["fee_amount"], row["fee_amount"])
        conn.execute(
            "UPDATE recreation_programs SET fee_amount = %s, fee_note = CASE WHEN %s <> '' THEN %s ELSE fee_note END WHERE id = %s",
            (price, words, words, row["id"]),
        )
        if words:
            _keep_words(conn, "recreation_programs", row, "fee_amount", words, price)


def _booked_fees(conn: Conn) -> None:
    for row in conn.execute("SELECT id, fee_amount FROM facility_reservations").fetchall():
        fee = booking_fees.read_old_fee(row["fee_amount"])
        conn.execute(
            "UPDATE facility_reservations SET fee_cents = %s, deposit_cents = %s, fee_note = %s WHERE id = %s",
            (fee.fee_cents, fee.deposit_cents, fee.words, row["id"]),
        )
    for row in conn.execute("SELECT id, fee_amount FROM program_registrations").fetchall():
        fee = booking_fees.read_old_fee(row["fee_amount"])
        conn.execute(
            "UPDATE program_registrations SET fee_cents = %s, fee_note = %s WHERE id = %s",
            (fee.fee_cents + fee.deposit_cents, fee.words, row["id"]),
        )


class _FeesAsAmounts(Migration):
    """Prices become formulas, and the fee of each booking an amount in cents. What an old text also said is kept as a note."""

    def apply(self, conn: Conn) -> None:
        # A restore leaves the checks of references for later, and a table cannot be changed while any waits.
        conn.execute("SET CONSTRAINTS ALL IMMEDIATE")
        conn.execute(_NEW_COLUMNS)
        if not _has_column(conn, "facility_reservations", "fee_amount"):
            return
        _facility_prices(conn)
        _program_prices(conn)
        _booked_fees(conn)
        conn.execute("ALTER TABLE facility_reservations DROP COLUMN fee_amount")
        conn.execute("ALTER TABLE program_registrations DROP COLUMN fee_amount")

    def make_way(self, conn: Conn) -> None:
        for table in _BOOKINGS:
            conn.execute(sql.SQL("ALTER TABLE {} ADD COLUMN IF NOT EXISTS fee_amount TEXT NOT NULL DEFAULT ''").format(sql.Identifier(table)))

    def older_columns(self, table: str) -> list[str]:
        return ["fee_amount"] if table in _BOOKINGS else []


MIGRATIONS: tuple[Migration, ...] = (
    _FeesAsAmounts(
        version="0001", name="fees_as_amounts", up="", repeat_on_restore=True,
    ),
)
