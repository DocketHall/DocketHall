"""Database rows that can be read by column name.

Every pooled connection returns `Row`. Read columns by name (`row["title"]`), so that adding or
reordering a column in a query cannot shift a value into the wrong place. A `Row` is still a tuple,
so positions and unpacking keep working.

Annotate a database connection as `Conn` and a cursor as `Cursor`, so that what comes out of a query is checked.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any, SupportsIndex, overload

import psycopg
from psycopg.cursor import BaseCursor


class Row(tuple[Any, ...]):
    __slots__ = ()
    _columns: dict[str, int] = {}

    # A column's name or position gives one value, whose type depends on the query; a slice gives a plain tuple.
    @overload
    def __getitem__(self, key: str | SupportsIndex) -> Any: ...
    @overload
    def __getitem__(self, key: slice) -> tuple[Any, ...]: ...
    def __getitem__(self, key: str | SupportsIndex | slice) -> Any:
        if isinstance(key, str):
            return super().__getitem__(self._columns[key])
        return super().__getitem__(key)

    def keys(self) -> list[str]:
        return list(self._columns)


@lru_cache(maxsize=2048)
def row_class(names: tuple[str, ...]) -> type[Row]:
    """A `Row` type for these columns. A name that appears twice cannot be read by name."""
    columns = {name: index for index, name in enumerate(names) if names.count(name) == 1}
    return type("Row", (Row,), {"__slots__": (), "_columns": columns})


def named_rows(cursor: BaseCursor[Any, Any]) -> type[Row]:
    """The psycopg row factory."""
    return row_class(tuple(column.name for column in cursor.description or []))


Conn = psycopg.Connection[Row]
Cursor = psycopg.Cursor[Row]


def returned_row(cursor: Cursor) -> Row:
    """The row of a query that always returns one, such as `COUNT(*)` or `INSERT ... RETURNING`."""
    return require_row(cursor.fetchone())


def require_row(row: Row | None) -> Row:
    """`row`, where it cannot be missing: it was inserted or locked by the same transaction."""
    if row is None:
        raise RuntimeError("A query that always returns a row returned none")
    return row
