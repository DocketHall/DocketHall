"""Rows for tests that stand in for the database."""

from app.rows import Row, row_class


def row(**columns: object) -> Row:
    return row_class(tuple(columns))(columns.values())
