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

"""The reports the assistant wrote about permits. Migration 0013 makes their table."""

from datetime import datetime

from ..rows import Conn, Row, returned_row


def permit_number(conn: Conn, permit_id: int) -> str | None:
    row = conn.execute("SELECT permit_number FROM permits WHERE id = %s", (permit_id,)).fetchone()
    return row["permit_number"] if row else None


def last_modified(conn: Conn, permit_id: int) -> datetime | None:
    """When the permit or its documents last changed."""
    row = conn.execute(
        "SELECT GREATEST("
        "  p.updated_at, "
        "  COALESCE((SELECT MAX(d.created_at) FROM permit_documents d WHERE d.permit_id = p.id), p.updated_at)"
        ") AS changed_at FROM permits p WHERE p.id = %s",
        (permit_id,),
    ).fetchone()
    return row["changed_at"] if row else None


def recent_reviews(conn: Conn, permit_id: int) -> list[Row]:
    return conn.execute(
        "SELECT id, check_type, model, report, created_by, created_at "
        "FROM permit_ai_reviews WHERE permit_id = %s ORDER BY id DESC LIMIT 20",
        (permit_id,),
    ).fetchall()


def latest_review(conn: Conn, permit_id: int, check_type: str) -> Row | None:
    return conn.execute(
        "SELECT id, check_type, model, report, created_by, created_at "
        "FROM permit_ai_reviews WHERE permit_id = %s AND check_type = %s ORDER BY id DESC LIMIT 1",
        (permit_id, check_type),
    ).fetchone()


def add_review(conn: Conn, permit_id: int, check_type: str, model: str, report: str, username: str) -> Row:
    return returned_row(conn.execute(
        "INSERT INTO permit_ai_reviews (permit_id, check_type, model, report, created_by) "
        "VALUES (%s, %s, %s, %s, %s) RETURNING id, check_type, model, report, created_by, created_at",
        (permit_id, check_type, model, report, username),
    ))
