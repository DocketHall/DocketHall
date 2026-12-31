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

"""Finding one permit, and who may see it. Only the permit's own row is read; ``loading.py`` reads all that hangs off it."""
from fastapi import HTTPException
from psycopg import sql

from ...auth.roles import has_permission
from ...db.rows import Conn, Row

# When the application was sent in: nothing for a draft. One entered without that step counts from when it was made.
SUBMITTED_AT = (
    "CASE WHEN permits.status <> 'draft' THEN COALESCE((SELECT MIN(a.created_at) FROM permit_activity_log a "
    "WHERE a.permit_id = permits.id AND a.action = 'Submitted'), permits.created_at) END AS submitted_at"
)

PERMIT_COLS = (
    "id, permit_number, applicant_user_id, applicant_username, "
    "permit_type_id, permit_use_id, permit_type_name, permit_use_name, "
    "applicant_name, applicant_email, applicant_phone, "
    "property_address, building_name, suite_name, parcel_id, owner_name, "
    "contractor_name, contractor_license, project_description, estimated_value_cents, "
    "accepted_terms, status, fee_amount_cents, payment_status, review_notes, reviewed_by, "
    "assigned_to, created_at, updated_at, issued_at, closed_at, expires_at, "
    "permit_kind, renewed_from_id, project_name, custom_data, planning_data, contractor_id, "
    "as_built_status, as_built_approved_by, as_built_approved_at, parcel_verified_by, "
    "assessment_final_date, escrow_required_cents, certificate_override_at, revocation_reason, revoked_from_status, " + SUBMITTED_AT
)


def permit_row(conn: Conn, permit_id: int) -> Row:
    """The permit's own row. Raises 404 when there is none."""
    row = conn.execute(
        sql.SQL("SELECT {} FROM permits WHERE id = %s").format(sql.SQL(PERMIT_COLS)),
        (permit_id,),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Permit not found")
    return row


def basic_permit(conn: Conn, permit_id: int) -> dict:
    """The permit's own fields, as they are stored, without anything that hangs off it."""
    row = permit_row(conn, permit_id)
    return dict(zip(row.keys(), row, strict=True))


def basic_permit_for(conn: Conn, permit_id: int, user: dict, refusal: str = "Access denied") -> dict:
    """The permit's own fields, for its applicant and the staff who handle permits. Everybody else is refused."""
    permit = basic_permit(conn, permit_id)
    check_permit_access(permit, user, refusal)
    return permit


def check_permit_access(permit: dict | Row, user: dict, refusal: str = "Access denied") -> None:
    """Refuse, in these words, everybody but the applicant and the staff who handle permits."""
    if permit["applicant_user_id"] != user["id"] and not has_permission(user, "permits.manage"):
        raise HTTPException(status_code=403, detail=refusal)
