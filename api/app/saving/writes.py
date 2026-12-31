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

"""Build one-row INSERT and UPDATE statements from the columns to be written.

The feature query modules use these, so that a screen and the assistant can write different
columns of the same table through one function. Columns left out of an insert take the table's
default. A value that is SQL, such as `NOW`, is written into the statement as it is.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from psycopg import sql
from ..db.rows import Conn, Row, returned_row
from .two_editors import ask_before_overwriting

NOW = sql.SQL("now()")


def _placed(value: Any) -> tuple[sql.Composable, list]:
    if isinstance(value, sql.Composable):
        return value, []
    return sql.Placeholder(), [value]


def _columns(returning: str) -> sql.Composable:
    return sql.SQL(returning)  # fixed column lists from the query modules


def insert_row(conn: Conn, table: str, values: dict, returning: str = "id") -> Row:
    placed = [_placed(value) for value in values.values()]
    query = sql.SQL("INSERT INTO {} ({}) VALUES ({}) RETURNING {}").format(
        sql.Identifier(table),
        sql.SQL(", ").join(map(sql.Identifier, values)),
        sql.SQL(", ").join(part for part, _ in placed),
        _columns(returning),
    )
    return returned_row(conn.execute(query, tuple(p for _, params in placed for p in params)))


def insert_row_if_new(conn: Conn, table: str, key: str, values: dict, returning: str = "id") -> Row | None:
    """Insert unless a row already has this `key` value; then None."""
    placed = [_placed(value) for value in values.values()]
    query = sql.SQL("INSERT INTO {} ({}) VALUES ({}) ON CONFLICT ({}) DO NOTHING RETURNING {}").format(
        sql.Identifier(table),
        sql.SQL(", ").join(map(sql.Identifier, values)),
        sql.SQL(", ").join(part for part, _ in placed),
        sql.Identifier(key),
        _columns(returning),
    )
    return conn.execute(query, tuple(p for _, params in placed for p in params)).fetchone()


def upsert_row(
    conn: Conn, table: str, key: str, values: dict, *, only_when_new: tuple[str, ...] = (),
    logged: tuple[str, str | int] | None = None, shown: Callable[[Row], dict] | None = None,
) -> None:
    """Insert the row, or change the one with this `key` value. `only_when_new` columns are not changed.

    Asks first when that would replace what somebody else wrote since the person opened the form; `logged` and
    `shown` are for that question, as in `ask_before_overwriting`.
    """
    changes = {column: values[column] for column in values if column not in only_when_new}
    values = values | ask_before_overwriting(conn, table, changes, {key: values[key]}, logged=logged, shown=shown)
    placed = [_placed(value) for value in values.values()]
    changed = [column for column in values if column != key and column not in only_when_new]
    query = sql.SQL("INSERT INTO {} ({}) VALUES ({}) ON CONFLICT ({}) DO UPDATE SET {}").format(
        sql.Identifier(table),
        sql.SQL(", ").join(map(sql.Identifier, values)),
        sql.SQL(", ").join(part for part, _ in placed),
        sql.Identifier(key),
        sql.SQL(", ").join(sql.SQL("{0} = EXCLUDED.{0}").format(sql.Identifier(column)) for column in changed),
    )
    conn.execute(query, tuple(p for _, params in placed for p in params))


def update_row(
    conn: Conn, table: str, changes: dict, where: dict, returning: str = "id", *, logged: tuple[str, str | int] | None = None,
    shown: Callable[[Row], dict] | None = None,
) -> Row | None:
    """Change the rows matching `where` (None means IS NULL) and return the first, or None.

    With nothing to change, the row is only read. Asks first when a change would replace what somebody else wrote
    since the person opened the form; `logged` and `shown` are for that question.
    """
    changes = ask_before_overwriting(conn, table, changes, where, logged=logged, shown=shown)
    params: list = []
    sets = []
    for column, value in changes.items():
        part, values = _placed(value)
        sets.append(sql.SQL("{} = {}").format(sql.Identifier(column), part))
        params.extend(values)
    conditions = []
    for column, value in where.items():
        if value is None:
            conditions.append(sql.SQL("{} IS NULL").format(sql.Identifier(column)))
        else:
            conditions.append(sql.SQL("{} = %s").format(sql.Identifier(column)))
            params.append(value)
    matching = sql.SQL(" AND ").join(conditions)
    if sets:
        query = sql.SQL("UPDATE {} SET {} WHERE {} RETURNING {}").format(
            sql.Identifier(table), sql.SQL(", ").join(sets), matching, _columns(returning)
        )
    else:
        query = sql.SQL("SELECT {} FROM {} WHERE {}").format(_columns(returning), sql.Identifier(table), matching)
    return conn.execute(query, tuple(params)).fetchone()
