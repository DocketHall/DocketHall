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

"""Columns that once held an amount of money as text, and now hold whole cents.

A ``TextToCents`` migration changes them. Each old column gives way to one or more new ones: ``fee_amount`` to
``fee_cents``, and where the text said more than an amount, to a column for the deposit or for the words. Its ``read``
says what each new column gets. A text it cannot read is listed by ``check`` before an upgrade, so that staff can correct
it first, and the Audit Log keeps what it said.

A backup from before the migration holds the texts. A restore brings the old columns back, puts the rows in and applies
the migration once more.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from psycopg import sql

from ..audit import record_audit
from .migration import Migration
from ..values.money import parse_plain_cents, read_cents, read_signed_cents
from ..db.rows import Conn, Row
from ..text.stand_ins import SYSTEM


def one_amount(column: str) -> Callable[[str], Mapping[str, object]]:
    """Reads a text that is one amount, such as "$1,234.50", into this column."""
    return lambda text: {column: read_cents(text)}


def amount_or_credit(column: str) -> Callable[[str], Mapping[str, object]]:
    """The same for one that may be below zero, such as "-5.00"."""
    return lambda text: {column: read_signed_cents(text)}


def amount_or_free(column: str) -> Callable[[str], Mapping[str, object]]:
    """The same for one that may say "Free"."""
    def read(text: str) -> dict[str, object]:
        cents = parse_plain_cents(text)
        if cents is None:
            raise ValueError(f"not one amount: {text!r}")
        return {column: cents}
    return read


@dataclass(frozen=True)
class OldAmount:
    """A column of texts, or of numbers of dollars, and what takes its place."""

    table: str
    column: str
    # Each new column and its type, such as ("fee_cents", "BIGINT CHECK (fee_cents >= 0)").
    # One that is NOT NULL needs a default, which an empty text leaves in place.
    into: tuple[tuple[str, str], ...]
    # The new values for a text that is not empty. Raises ValueError when it cannot be read.
    read: Callable[[str], Mapping[str, object]]
    # A text column of the same table that takes a text which is no amount, before what it says already.
    words_to: str = ""
    # Whether staff are asked, before the upgrade, to correct a text that cannot be read.
    ask: bool = True

    def is_there(self, conn: Conn) -> bool:
        return conn.execute(
            "SELECT 1 FROM information_schema.columns WHERE table_schema = current_schema() AND table_name = %s AND column_name = %s",
            (self.table, self.column),
        ).fetchone() is not None

    def filled_in(self, conn: Conn) -> list[Row]:
        return conn.execute(
            sql.SQL("SELECT id, BTRIM({0}::text) AS typed FROM {1} WHERE BTRIM({0}::text) <> '' ORDER BY id").format(
                sql.Identifier(self.column), sql.Identifier(self.table)
            )
        ).fetchall()

    def values(self, typed: str) -> Mapping[str, object] | None:
        """What the new columns get, or None when the text cannot be read."""
        try:
            return self.read(typed)
        except ValueError:
            return None


def _change(conn: Conn, old: OldAmount) -> None:
    table, column = sql.Identifier(old.table), sql.Identifier(old.column)
    for name, kind in old.into:
        conn.execute(
            sql.SQL("ALTER TABLE {} ADD COLUMN IF NOT EXISTS {} ").format(table, sql.Identifier(name)) + sql.SQL(kind)
        )
    for row in old.filled_in(conn):
        values = old.values(row["typed"])
        if values is None and old.words_to:
            conn.execute(
                sql.SQL("UPDATE {0} SET {1} = concat_ws(' · ', %s::text, NULLIF(BTRIM({1}), '')) WHERE id = %s").format(
                    table, sql.Identifier(old.words_to)
                ),
                (row["typed"], row["id"]),
            )
            continue
        if values is None:
            record_audit(
                SYSTEM, "system.removed_unreadable_amount", old.table, row["id"],
                f"Removed '{row['typed']}' from {old.column}: it is not an amount", conn=conn,
            )
            continue
        conn.execute(
            sql.SQL("UPDATE {} SET {} WHERE id = %s").format(
                table, sql.SQL(", ").join(sql.SQL("{} = %s").format(sql.Identifier(name)) for name in values)
            ),
            (*values.values(), row["id"]),
        )
    # A restore leaves the checks of references for later, and a table cannot be changed while any waits.
    conn.execute("SET CONSTRAINTS ALL IMMEDIATE")
    conn.execute(sql.SQL("ALTER TABLE {} DROP COLUMN {}").format(table, column))


@dataclass(frozen=True)
class TextToCents(Migration):
    """The migration that puts whole cents in the place of these texts."""

    up: str | Callable = ""
    repeat_on_restore: bool = True
    amounts: tuple[OldAmount, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "check", self._unreadable)

    def _unreadable(self, conn: Conn) -> list[str]:
        return [
            f"{old.table} {row['id']}: {old.column} is '{row['typed']}', which is not an amount"
            for old in self.amounts if old.ask and not old.words_to and old.is_there(conn)
            for row in old.filled_in(conn) if old.values(row["typed"]) is None
        ]

    def apply(self, conn: Conn) -> None:
        for old in self.amounts:
            if old.is_there(conn):
                _change(conn, old)

    def make_way(self, conn: Conn) -> None:
        for old in self.amounts:
            conn.execute(sql.SQL("ALTER TABLE {} ADD COLUMN IF NOT EXISTS {} TEXT NOT NULL DEFAULT ''").format(
                sql.Identifier(old.table), sql.Identifier(old.column)
            ))

    def older_columns(self, table: str) -> list[str]:
        return [old.column for old in self.amounts if old.table == table]
