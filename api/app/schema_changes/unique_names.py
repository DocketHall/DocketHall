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

"""Names and numbers of which a city has only one, whatever the capitals: ``R-12`` and ``r-12`` are the same parcel.

The database refuses a second one, by an index on LOWER(column) that a ``OneOfEach`` migration makes. The code answers
``UniqueViolation`` with status 409 and does not look first: two people could add the same name at once.

A backup from before the migration may hold two of a name. A restore takes the index away, puts the rows in and applies
the migration again, so they are renamed as they were in the city itself.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from itertools import chain, count

from psycopg import sql

from ..text.stand_ins import SYSTEM
from ..audit import record_audit
from .migration import Migration
from ..db.rows import Conn


def first_free(conn: Conn, table: str, column: str, number: str) -> str:
    """A number the software gives, with -2 or higher after it if somebody already typed that number."""
    taken = sql.SQL("SELECT 1 FROM {} WHERE LOWER({}) = LOWER(%s)").format(sql.Identifier(table), sql.Identifier(column))
    choices = chain([number], (f"{number}-{n}" for n in count(2)))
    return next(choice for choice in choices if not conn.execute(taken, (choice,)).fetchone())


@dataclass(frozen=True)
class Name:
    """A column whose text no two rows share. ``within`` is the column to which that is limited, such as the chapter of
    a section. Empty names are not compared."""

    table: str
    column: str
    within: str | None = None

    @property
    def index(self) -> str:
        return f"{self.table}_{self.column}_any_case_uniq"


def _keep_one_of_each(conn: Conn, name: Name) -> None:
    """Make the index. Of rows that already share a name, the oldest keeps it and the others get a number after it.

    The Audit Log says what was renamed.
    """
    table, column, within = name.table, name.column, name.within
    group = sql.Identifier(within) if within else sql.SQL("0")
    rows = conn.execute(
        sql.SQL("SELECT id, {0} AS name, LOWER({0}) AS lowered, {1} AS inside FROM {2} WHERE {0} <> '' ORDER BY id").format(
            sql.Identifier(column), group, sql.Identifier(table)
        )
    ).fetchall()
    used = {(row["inside"], row["lowered"]) for row in rows}
    kept = set()
    for row in rows:
        inside, lowered, old = row["inside"], row["lowered"], row["name"]
        if (inside, lowered) not in kept:
            kept.add((inside, lowered))
            continue
        # Only the number is added, so what the database made of the name's capitals still holds.
        ending = next(f" ({n})" for n in count(2) if (inside, f"{lowered} ({n})") not in used)
        used.add((inside, lowered + ending))
        conn.execute(
            sql.SQL("UPDATE {} SET {} = %s WHERE id = %s").format(sql.Identifier(table), sql.Identifier(column)), (old + ending, row["id"])
        )
        record_audit(SYSTEM, "system.renamed_duplicate", table, row["id"], f"Renamed '{old}' to '{old + ending}': another had that name", conn=conn)
    conn.execute(
        sql.SQL("CREATE UNIQUE INDEX {} ON {} ({}LOWER({})) WHERE {} <> ''").format(
            sql.Identifier(name.index), sql.Identifier(table),
            sql.SQL("{}, ").format(group) if within else sql.SQL(""), sql.Identifier(column), sql.Identifier(column),
        )
    )


@dataclass(frozen=True)
class OneOfEach(Migration):
    """The migration that gives these names their indexes. ``first`` runs before it, such as to join rows with one name."""

    up: str | Callable = ""
    repeat_on_restore: bool = True
    names: tuple[Name, ...] = ()
    first: Callable[[Conn], None] | None = None

    def apply(self, conn: Conn) -> None:
        if self.first:
            self.first(conn)
        for name in self.names:
            _keep_one_of_each(conn, name)

    def make_way(self, conn: Conn) -> None:
        conn.execute(sql.SQL("DROP INDEX {}").format(sql.SQL(", ").join(sql.Identifier(name.index) for name in self.names)))
