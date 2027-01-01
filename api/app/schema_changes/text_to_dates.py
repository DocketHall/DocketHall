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

"""Columns that once held a date as text, and now hold a date.

A ``TextToDates`` migration changes them. An empty text becomes no date (NULL). A text that is no date cannot be kept:
``check`` lists each one before an upgrade, so that staff can correct it first, and the Audit Log keeps what it said.

A backup from before the migration holds texts. A restore makes the columns text again, puts the rows in and applies the
migration once more.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from psycopg import sql

from ..audit import record_audit
from ..values.dates import read_date
from .migration import Migration
from ..db.rows import Conn, Row
from ..text.stand_ins import SYSTEM


def _is_text(conn: Conn, table: str, column: str) -> bool:
    row = conn.execute(
        "SELECT data_type FROM information_schema.columns "
        "WHERE table_schema = current_schema() AND table_name = %s AND column_name = %s",
        (table, column),
    ).fetchone()
    return row is not None and row["data_type"] == "text"


def _filled_in(conn: Conn, table: str, column: str) -> list[Row]:
    return conn.execute(
        sql.SQL("SELECT id, BTRIM({0}) AS typed FROM {1} WHERE BTRIM({0}) <> '' ORDER BY id").format(
            sql.Identifier(column), sql.Identifier(table)
        )
    ).fetchall()


def unreadable(conn: Conn, table: str, column: str) -> list[Row]:
    """The rows whose text is no date, each with its `id` and what was `typed`. None once the column holds dates."""
    if not _is_text(conn, table, column):
        return []
    return [row for row in _filled_in(conn, table, column) if not _iso(row["typed"])]


def _iso(text: str) -> str:
    """The same day as 2026-08-16, or "" when the text is no date."""
    try:
        return read_date(text).isoformat()
    except ValueError:
        return ""


def _change(conn: Conn, table: str, column: str) -> None:
    names = {"table": sql.Identifier(table), "column": sql.Identifier(column)}
    for row in _filled_in(conn, table, column):
        day = _iso(row["typed"])
        if day == row["typed"]:
            continue
        conn.execute(sql.SQL("UPDATE {table} SET {column} = %s WHERE id = %s").format(**names), (day, row["id"]))
        if not day:
            record_audit(
                SYSTEM, "system.removed_unreadable_date", table, row["id"],
                f"Removed '{row['typed']}' from {column}: it is not a date", conn=conn,
            )
    conn.execute(sql.SQL(
        "ALTER TABLE {table} ALTER COLUMN {column} DROP DEFAULT, ALTER COLUMN {column} DROP NOT NULL, "
        "ALTER COLUMN {column} TYPE DATE USING NULLIF(BTRIM({column}), '')::date"
    ).format(**names))


@dataclass(frozen=True)
class TextToDates(Migration):
    """The migration that makes these columns, each a table and its column, hold dates.

    ``first`` runs before it, for a row whose text meant something though it was no date.
    """

    up: str | Callable = ""
    repeat_on_restore: bool = True
    columns: tuple[tuple[str, str], ...] = ()
    first: Callable[[Conn], None] | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "check", self._unreadable)

    def _unreadable(self, conn: Conn) -> list[str]:
        return [
            f"{table} {row['id']}: {column} is '{row['typed']}', which is not a date"
            for table, column in self.columns for row in unreadable(conn, table, column)
        ]

    def apply(self, conn: Conn) -> None:
        waiting = [(table, column) for table, column in self.columns if _is_text(conn, table, column)]
        if waiting:
            # A restore leaves the checks of references for later, and a table cannot be changed while any waits.
            conn.execute("SET CONSTRAINTS ALL IMMEDIATE")
        if self.first:
            self.first(conn)
        for table, column in waiting:
            _change(conn, table, column)

    def make_way(self, conn: Conn) -> None:
        for table, column in self.columns:
            conn.execute(sql.SQL(
                "ALTER TABLE {table} ALTER COLUMN {column} TYPE TEXT USING COALESCE({column}::text, ''), "
                "ALTER COLUMN {column} SET DEFAULT '', ALTER COLUMN {column} SET NOT NULL"
            ).format(table=sql.Identifier(table), column=sql.Identifier(column)))
