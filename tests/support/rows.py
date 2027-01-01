"""Rows for tests that stand in for the database."""

from app.db.rows import Row, row_class


def row(**columns: object) -> Row:
    return row_class(tuple(columns))(columns.values())


def add_row(table: str, **values) -> int:
    """Store a row straight in the database, for a test that needs several alike, and return its ID."""
    from app.db import pool
    from app.saving.writes import insert_row

    with pool.connection() as conn:
        return insert_row(conn, table, values)["id"]


def column(table: str, name: str) -> list:
    """What each row has in this column, in the order the rows were added."""
    from app.db import pool

    with pool.connection() as conn:
        return [found[name] for found in conn.execute(f"SELECT {name} FROM {table} ORDER BY id").fetchall()]
