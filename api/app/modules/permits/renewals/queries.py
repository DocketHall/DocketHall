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

"""The SQL behind renewing permits, the yearly renewal bills and the reminders."""
from __future__ import annotations

from datetime import date

from psycopg import sql

from ....db.rows import Conn, Row, returned_row
from ....saving.writes import insert_row
from ..contractors.licenses import _CONTRACTOR_COLS
from ..queries import _COMP_COLS
from ..schema import FAILED_RENEWAL_STATUSES, FINISHED_PERMIT_STATUSES

# ------------------------------------------------------------------ renewing one permit


def unfinished_renewal(conn: Conn, permit_id: int) -> str | None:
    """The number of a renewal of this permit that is not finished."""
    row = conn.execute(
        "SELECT id, permit_number FROM permits "
        "WHERE renewed_from_id = %s AND status <> ALL(%s) "
        "LIMIT 1",
        (permit_id, list(FINISHED_PERMIT_STATUSES)),
    ).fetchone()
    return row["permit_number"] if row else None


def insert_renewal(conn: Conn, values: dict) -> int:
    return insert_row(conn, "permits", values)["id"]


def copy_checked_details(conn: Conn, from_id: int, to_id: int) -> None:
    """Who checked the parcel, and who set the applicant's email address."""
    conn.execute(
        "UPDATE permits n SET parcel_verified_by = s.parcel_verified_by, "
        "applicant_email_set_by = s.applicant_email_set_by FROM permits s WHERE n.id = %s AND s.id = %s",
        (to_id, from_id),
    )


# ------------------------------------------------------------------ what is up for renewal


def lock_yearly_licenses(conn: Conn) -> None:
    # harmless: without a condition it locks more permits than it has to
    conn.execute("SELECT id FROM permits WHERE permit_kind = 'annual_license' AND expires_at IS NOT NULL ORDER BY id FOR UPDATE")


def licenses_expiring(conn: Conn, first: date, last: date, *, sold_permits: list[int], sold_types: list[int]) -> list[Row]:
    """Yearly licenses in force that nobody has renewed, without the permits and types that came with a purchase."""
    return conn.execute(
        "SELECT id, permit_number, permit_type_name, permit_kind, applicant_name, applicant_email, "
        "       property_address, permit_type_id, permit_use_id, estimated_value_cents, expires_at "
        "FROM permits "
        "WHERE permit_kind = 'annual_license' AND expires_at BETWEEN %s AND %s AND status IN ('approved', 'issued') "
        "AND NOT EXISTS (SELECT 1 FROM permits n WHERE n.renewed_from_id = permits.id AND n.status <> ALL(%s)) "
        "AND NOT permits.id = ANY(%s) "
        "AND (permit_type_id IS NULL OR NOT permit_type_id = ANY(%s)) "
        "ORDER BY expires_at ASC, id ASC",
        (first, last, list(FAILED_RENEWAL_STATUSES), sold_permits, sold_types),
    ).fetchall()


def programs_due(conn: Conn, first: date, last: date) -> list[Row]:
    return conn.execute(
        "SELECT id, program_type, property_address, owner_name, local_agent_name, local_agent_email, next_inspection_date "
        "FROM recurring_compliance_programs "
        "WHERE status = 'active' AND next_inspection_date BETWEEN %s AND %s "
        "ORDER BY next_inspection_date ASC, id ASC",
        (first, last),
    ).fetchall()


def registrations_expiring(conn: Conn, first: date, last: date) -> list[Row]:
    return conn.execute(
        "SELECT id, license_number, business_name, contact_name, email, address, license_expires_at "
        "FROM contractor_licenses "
        "WHERE status IN ('active', 'expired') AND license_expires_at BETWEEN %s AND %s "
        "ORDER BY license_expires_at ASC, id ASC",
        (first, last),
    ).fetchall()


def bills_can_be_made(conn: Conn) -> bool:
    """Whether the table of bills exists."""
    return bool(returned_row(conn.execute("SELECT to_regclass('municipal_bills')"))[0])


def bills_with_references(conn: Conn, references: list[str]) -> list[Row]:
    return conn.execute(
        "SELECT reference_number, payment_status, amount_due_cents FROM municipal_bills WHERE reference_number = ANY(%s)",
        (references,),
    ).fetchall()


# ------------------------------------------------------------------ reminders


def reviewed_contractors(conn: Conn) -> list[Row]:
    """Without those that wait for review, and without the revoked."""
    return conn.execute(
        sql.SQL("SELECT {} FROM contractor_licenses WHERE status NOT IN ('pending', 'revoked')").format(sql.SQL(_CONTRACTOR_COLS))
    ).fetchall()


def programs_to_inspect(conn: Conn) -> list[Row]:
    return conn.execute(
        sql.SQL("SELECT {} FROM recurring_compliance_programs WHERE status IN ('active', 'non_compliant')").format(
            sql.SQL(_COMP_COLS)
        )
    ).fetchall()
