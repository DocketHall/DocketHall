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
"""The SQL behind the fees that staff list themselves."""
from __future__ import annotations

from ....db.rows import Conn, Row
from ....saving.writes import NOW, insert_row, update_row
from ....text.search_words import each_word

FEE_COLS = "id, category, name, fee, note, sort_order, is_public, created_at, updated_at"
_IN_ORDER = "ORDER BY category ASC, sort_order ASC, name ASC, id ASC"


def all_fees(conn: Conn) -> list[Row]:
    return conn.execute(f"SELECT {FEE_COLS} FROM city_fees {_IN_ORDER}").fetchall()


def public_fees(conn: Conn) -> list[Row]:
    return conn.execute(f"SELECT {FEE_COLS} FROM city_fees WHERE is_public {_IN_ORDER}").fetchall()


def fees_matching(conn: Conn, words: str) -> list[Row]:
    return conn.execute(
        f"SELECT {FEE_COLS} FROM city_fees "
        f"WHERE is_public AND concat_ws(' ', category, name, note) ILIKE ALL(%s) {_IN_ORDER} LIMIT 6",
        (each_word(words),),
    ).fetchall()


def insert_fee(conn: Conn, values: dict) -> Row:
    return insert_row(conn, "city_fees", values, FEE_COLS)


def update_fee(conn: Conn, fee_id: int, changes: dict) -> Row | None:
    return update_row(conn, "city_fees", {**changes, "updated_at": NOW}, {"id": fee_id}, FEE_COLS)


def delete_fee(conn: Conn, fee_id: int) -> Row | None:
    return conn.execute("DELETE FROM city_fees WHERE id = %s RETURNING id, name", (fee_id,)).fetchone()
