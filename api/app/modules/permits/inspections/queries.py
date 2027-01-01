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

"""The SQL behind inspections, certificates of occupancy and the check of a printed paper. The lists are in the queries of permits."""
from __future__ import annotations

from psycopg import sql

from ....db.rows import Conn, Row, returned_row
from ....saving.writes import NOW, insert_row

# ------------------------------------------------------------------ inspections


def count_inspections(conn: Conn, permit_id: int) -> int:
    return returned_row(conn.execute("SELECT COUNT(*) FROM permit_inspections WHERE permit_id = %s", (permit_id,)))[0]


def waiting_or_passed(conn: Conn, permit_id: int, inspection_type: str) -> Row | None:
    """The result of an inspection of this type that is still to come or has passed."""
    return conn.execute(
        "SELECT result FROM permit_inspections WHERE permit_id = %s AND lower(inspection_type) = lower(%s) "
        "AND result IN ('scheduled', 'passed') LIMIT 1",
        (permit_id, inspection_type),
    ).fetchone()


def insert_inspection(conn: Conn, values: dict, *, completed: bool) -> None:
    insert_row(conn, "permit_inspections", {**values, "completed_at": NOW if completed else None})


def lock_inspection(conn: Conn, permit_id: int, inspection_id: int) -> Row | None:
    return conn.execute(
        "SELECT inspection_type, result, scheduled_date, requested_window, awaiting_confirmation, checklist, notes "
        "FROM permit_inspections WHERE id = %s AND permit_id = %s FOR UPDATE",
        (inspection_id, permit_id),
    ).fetchone()


def update_inspection(
    conn: Conn, permit_id: int, inspection_id: int, values: dict, *, completed: bool | None
) -> Row | None:
    """Change an inspection. None leaves a column as it is.

    The date is written, also as None, when `date_sent` is true. `answered` ends the wait for staff to confirm it.
    `completed` keeps the first time of completion or sets it to now, False clears it, and None leaves it.
    """
    completed_at = sql.SQL("")
    if completed:
        completed_at = sql.SQL(", completed_at = COALESCE(completed_at, now())")
    elif completed is False:
        completed_at = sql.SQL(", completed_at = NULL")
    return conn.execute(
        sql.SQL(
            "UPDATE permit_inspections SET "
            "scheduled_date = CASE WHEN %(date_sent)s THEN %(scheduled_date)s::date ELSE scheduled_date END, "
            "requested_window = COALESCE(%(requested_window)s, requested_window), "
            "inspector = COALESCE(%(inspector)s, inspector), "
            "result = COALESCE(%(result)s, result), "
            "notes = COALESCE(%(notes)s, notes), "
            "checklist = COALESCE(%(checklist)s::jsonb, checklist), "
            "signature_data = COALESCE(%(signature_data)s, signature_data), "
            "signed_by = COALESCE(%(signed_by)s, signed_by), "
            "awaiting_confirmation = awaiting_confirmation AND NOT %(answered)s{} "
            "WHERE id = %(id)s AND permit_id = %(permit_id)s "
            "RETURNING inspection_type, result, scheduled_date, requested_window, inspector, checklist, notes, awaiting_confirmation"
        ).format(completed_at),
        {**values, "id": inspection_id, "permit_id": permit_id},
    ).fetchone()


def delete_inspection(conn: Conn, permit_id: int, inspection_id: int) -> Row | None:
    return conn.execute(
        "DELETE FROM permit_inspections WHERE id = %s AND permit_id = %s "
        "RETURNING inspection_type, result, scheduled_date, awaiting_confirmation",
        (inspection_id, permit_id),
    ).fetchone()


# ------------------------------------------------------------------ certificates


def lock_permit_for_certificate(conn: Conn, permit_id: int) -> None:
    conn.execute("SELECT 1 FROM permits WHERE id = %s FOR UPDATE", (permit_id,))


def allow_certificate_without_passing(conn: Conn, permit_id: int, reason: str, username: str) -> None:
    conn.execute(
        "UPDATE permits SET certificate_override_reason = %s, certificate_override_by = %s, "
        "certificate_override_at = now(), updated_at = now() WHERE id = %s",
        (reason, username, permit_id),
    )


def withdraw_certificate_override(conn: Conn, permit_id: int) -> None:
    """A certificate issued without passing does not cover a later bad result: staff decide again."""
    conn.execute("UPDATE permits SET certificate_override_at = NULL WHERE id = %s", (permit_id,))


# ------------------------------------------------------------------ checking a printed permit or certificate


def verify_code(conn: Conn, table: str, record_id: int) -> Row | None:
    return conn.execute(
        sql.SQL("SELECT verify_code FROM {} WHERE id = %s").format(sql.Identifier(table)), (record_id,)
    ).fetchone()


def printed_record(conn: Conn, code: str) -> Row | None:
    """The permit, but never a draft, or the compliance program with this code."""
    return conn.execute(
        "SELECT 'Permit ' || permit_number AS name, property_address, status, "
        "NULL AS last_result, NULL::date AS last_inspected_date, NULL::date AS next_inspection_date FROM permits "
        "WHERE verify_code = %(code)s AND status <> 'draft' "
        "UNION ALL "
        "SELECT 'Compliance certificate ' || COALESCE(NULLIF(certificate_number, ''), 'PROG-' || id), property_address, status, "
        "last_result, last_inspected_date, next_inspection_date "
        "FROM recurring_compliance_programs WHERE verify_code = %(code)s",
        {"code": code},
    ).fetchone()
