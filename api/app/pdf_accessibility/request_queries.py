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

"""The SQL on residents' requests for an accessible version of a document."""
from __future__ import annotations

from datetime import datetime

from ..db.rows import Conn, Row, returned_row

_REQUEST_COLS = (
    "id, source_type, source_id, document_title, document_url, requester_name, requester_email, "
    "notes, status, sla_target_days, due_at, resolution_note, resolved_by, resolved_at, created_at, updated_at, "
    "requester_phone"
)


def requests_from_address_today(conn: Conn, email: str) -> int:
    """How many requests came from this address in the last 24 hours."""
    return returned_row(conn.execute(
        "SELECT COUNT(*) FROM pdf_remediation_requests "
        "WHERE LOWER(requester_email) = LOWER(%s) AND created_at > now() - interval '1 day'",
        (email,),
    ))[0]


def insert_request(
    conn: Conn, *, source_type: str, source_id: int | None, document_title: str, document_url: str, requester_name: str,
    requester_email: str, requester_phone: str, notes: str, sla_target_days: int, due_at: datetime,
) -> Row:
    return returned_row(conn.execute(
        "INSERT INTO pdf_remediation_requests "
        "(source_type, source_id, document_title, document_url, requester_name, requester_email, requester_phone, "
        " notes, status, sla_target_days, due_at) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'open', %s, %s) "
        f"RETURNING {_REQUEST_COLS}",
        (
            source_type, source_id, document_title, document_url, requester_name, requester_email, requester_phone,
            notes, sla_target_days, due_at,
        ),
    ))


def requests_with_status(conn: Conn, status: str, limit: int, offset: int) -> list[Row]:
    return conn.execute(
        f"SELECT {_REQUEST_COLS} FROM pdf_remediation_requests WHERE status = %s "
        "ORDER BY due_at ASC NULLS LAST, created_at DESC, id DESC LIMIT %s OFFSET %s",
        (status, limit, offset),
    ).fetchall()


def all_requests(conn: Conn, limit: int, offset: int) -> list[Row]:
    """Open ones first, then those in progress, then the rest."""
    return conn.execute(
        f"SELECT {_REQUEST_COLS} FROM pdf_remediation_requests "
        "ORDER BY CASE status WHEN 'open' THEN 0 WHEN 'in_progress' THEN 1 ELSE 2 END, "
        "due_at ASC NULLS LAST, created_at DESC, id DESC LIMIT %s OFFSET %s",
        (limit, offset),
    ).fetchall()


def lock_request(conn: Conn, request_id: int) -> Row | None:
    return conn.execute(
        "SELECT status FROM pdf_remediation_requests WHERE id = %s FOR UPDATE", (request_id,)
    ).fetchone()


def update_request(
    conn: Conn, request_id: int, *, status: str, resolution_note: str | None, is_done: bool, username: str,
) -> Row | None:
    """Change the status, and the note unless it is None. One that is done also records who finished it and when."""
    return conn.execute(
        "UPDATE pdf_remediation_requests "
        "SET status = %s, resolution_note = COALESCE(%s, resolution_note), "
        "    resolved_by = CASE WHEN %s THEN %s ELSE resolved_by END, "
        "    resolved_at = CASE WHEN %s THEN now() ELSE resolved_at END, "
        "    updated_at = now() "
        f"WHERE id = %s RETURNING {_REQUEST_COLS}",
        (status, resolution_note, is_done, username, is_done, request_id),
    ).fetchone()
