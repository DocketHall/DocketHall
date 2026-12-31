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

"""The SQL behind changes to the compliance programs and their certificates. The lists are in the queries of permits."""
from __future__ import annotations

from datetime import date

from psycopg import sql

from ....db.rows import Conn, Row, returned_row
from ....saving.writes import insert_row
from ..queries import _COMP_COLS


def program(conn: Conn, program_id: int) -> Row | None:
    return conn.execute(
        sql.SQL("SELECT {} FROM recurring_compliance_programs WHERE id = %s").format(sql.SQL(_COMP_COLS)),
        (program_id,),
    ).fetchone()


def lock_program(conn: Conn, program_id: int) -> Row | None:
    return conn.execute(
        sql.SQL("SELECT {} FROM recurring_compliance_programs WHERE id = %s FOR UPDATE").format(sql.SQL(_COMP_COLS)),
        (program_id,),
    ).fetchone()


def insert_program(conn: Conn, values: dict) -> Row:
    return insert_row(conn, "recurring_compliance_programs", values, _COMP_COLS)


def update_program(conn: Conn, program_id: int, values: dict) -> Row | None:
    """Change a program. None leaves a column as it is, except the two dates, which are always written."""
    return conn.execute(
        "UPDATE recurring_compliance_programs SET "
        "program_type = COALESCE(%(program_type)s, program_type), "
        "property_address = COALESCE(%(property_address)s, property_address), "
        "parcel_id = COALESCE(%(parcel_id)s, parcel_id), "
        "unit_count = COALESCE(%(unit_count)s, unit_count), "
        "owner_name = COALESCE(%(owner_name)s, owner_name), "
        "local_agent_name = COALESCE(%(local_agent_name)s, local_agent_name), "
        "local_agent_phone = COALESCE(%(local_agent_phone)s, local_agent_phone), "
        "local_agent_email = COALESCE(%(local_agent_email)s, local_agent_email), "
        "cycle_months = COALESCE(%(cycle_months)s, cycle_months), "
        "last_inspected_date = %(last_inspected_date)s, "
        "next_inspection_date = %(next_inspection_date)s, "
        "last_result = COALESCE(%(last_result)s, last_result), "
        "inspector = COALESCE(%(inspector)s, inspector), "
        "certificate_number = COALESCE(%(certificate_number)s, certificate_number), "
        "status = COALESCE(%(status)s, status), "
        "notes = COALESCE(%(notes)s, notes), "
        # A new result needs a new decision about the certificate.
        "certificate_override_at = CASE WHEN COALESCE(%(last_result)s, last_result) = last_result THEN certificate_override_at END, "
        "updated_at = now() "
        f"WHERE id = %(id)s RETURNING {_COMP_COLS}",
        {**values, "id": program_id},
    ).fetchone()


def save_result(
    conn: Conn, program_id: int, *, inspected: date, next_due: date, result: str, inspector: str, status: str,
    certificate_number: str, notes: str,
) -> Row:
    """Write an inspection's result, and withdraw a certificate issued without passing."""
    return returned_row(conn.execute(
        "UPDATE recurring_compliance_programs SET "
        "last_inspected_date = %s, next_inspection_date = %s, last_result = %s, "
        "inspector = %s, status = %s, certificate_number = %s, notes = %s, "
        "certificate_override_at = NULL, updated_at = now() "
        f"WHERE id = %s RETURNING {_COMP_COLS}",
        (inspected, next_due, result, inspector, status, certificate_number, notes, program_id),
    ))


def allow_certificate_without_passing(conn: Conn, program_id: int, number: str, reason: str, username: str) -> Row | None:
    return conn.execute(
        "UPDATE recurring_compliance_programs SET certificate_number = %s, certificate_override_reason = %s, "
        "certificate_override_by = %s, certificate_override_at = now(), updated_at = now() "
        f"WHERE id = %s RETURNING {_COMP_COLS}",
        (number, reason, username, program_id),
    ).fetchone()


def delete_program(conn: Conn, program_id: int) -> Row | None:
    return conn.execute(
        "DELETE FROM recurring_compliance_programs WHERE id = %s RETURNING program_type, property_address",
        (program_id,),
    ).fetchone()
