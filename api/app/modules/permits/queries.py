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


"""The SQL behind the lists and lookups that staff see on the screens and that the assistant uses.

Where a screen and the assistant ask different things, their queries are side by side, so that a change to what
is hidden can be made to both.
"""
from __future__ import annotations

from psycopg import sql

from ...search_words import containing, each_word
from ...rows import Conn, Row
from .contractors import _CONTRACTOR_COLS
from .loading import _PERMIT_COLS

# ------------------------------------------------------------------ permits


def permit_by_number(conn: Conn, number: str) -> Row | None:
    """The permit with this number, in upper or lower case. A draft is found too."""
    return conn.execute(
        "SELECT id, permit_number, permit_type_name, permit_use_name, applicant_name, applicant_email, "
        "applicant_phone, owner_name, property_address, parcel_id, project_description, estimated_value, "
        "status, fee_amount, payment_status, review_notes, custom_data, planning_data, "
        "CASE WHEN status <> 'draft' THEN COALESCE((SELECT MIN(a.created_at) FROM permit_activity_log a "
        "WHERE a.permit_id = permits.id AND a.action = 'Submitted'), permits.created_at) END AS submitted_at "
        "FROM permits WHERE UPPER(permit_number) = UPPER(%s)",
        (number,),
    ).fetchone()


def received_permits(conn: Conn, *, limit: int, offset: int) -> list[Row]:
    """The staff list: every application the city has received, so no drafts."""
    return conn.execute(
        sql.SQL(
            "SELECT {} FROM permits WHERE status <> 'draft' ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s"
        ).format(sql.SQL(_PERMIT_COLS)),
        (limit, offset),
    ).fetchall()


# When the application was sent in. One entered without that step counts from when it was made.
_SUBMITTED_AT = (
    "CASE WHEN status <> 'draft' THEN COALESCE((SELECT MIN(a.created_at) FROM permit_activity_log a "
    "WHERE a.permit_id = permits.id AND a.action = 'Submitted'), permits.created_at) END AS submitted_at"
)


def search_permits(conn: Conn, text: str, status: str, *, limit: int, oldest_first: bool = False) -> list[Row]:
    """Permits by address, number or type, newest first, for staff. Drafts are left out unless that is the status."""
    return conn.execute(
        sql.SQL(
            "SELECT permit_number, permit_type_name, permit_use_name, property_address, status, fee_amount, {} "
            "FROM permits WHERE concat_ws(' ', property_address, permit_number, permit_type_name) ILIKE ALL(%s) "
            "AND ((%s = '' AND status <> 'draft') OR status = %s) ORDER BY {} LIMIT %s"
        ).format(sql.SQL(_SUBMITTED_AT), sql.SQL("submitted_at, id" if oldest_first else "id DESC")),
        (each_word(text), status, status, limit),
    ).fetchall()


# ------------------------------------------------------------------ stored documents


def permit_document(conn: Conn, permit_id: int, document_id: int) -> Row | None:
    """One document of this permit, replaced or not, with where its file is stored."""
    return conn.execute(
        "SELECT id, filename, doc_category, content_type, object_key, is_superseded "
        "FROM permit_documents WHERE permit_id = %s AND id = %s",
        (permit_id, document_id),
    ).fetchone()


def current_documents(conn: Conn, permit_id: int, *, limit: int) -> list[Row]:
    """The permit's first documents that have not been replaced, with where their files are stored."""
    return conn.execute(
        "SELECT id, filename, doc_category, content_type, object_key, is_superseded "
        "FROM permit_documents WHERE permit_id = %s AND COALESCE(is_superseded, FALSE) = FALSE "
        "ORDER BY id ASC LIMIT %s",
        (permit_id, limit),
    ).fetchall()


# ------------------------------------------------------------------ inspections


def inspection_queue(conn: Conn, result: str, inspector: str, *, limit: int, offset: int) -> list[Row]:
    """Inspections in the order of the visits. Those without a date come last."""
    return conn.execute(
        "SELECT i.id, i.permit_id, p.permit_number, p.property_address, p.permit_type_name, "
        "       i.inspection_type, i.scheduled_date, i.requested_window, i.inspector, "
        "       i.result, i.notes, i.checklist, i.signature_data, i.signed_by, i.completed_at, i.created_at, i.awaiting_confirmation "
        "FROM permit_inspections i "
        "JOIN permits p ON p.id = i.permit_id "
        "WHERE (%s = '' OR i.result = %s) "
        "AND i.inspector ILIKE ALL(%s) "
        "ORDER BY CASE WHEN i.scheduled_date = '' THEN 1 ELSE 0 END, i.scheduled_date ASC, i.id ASC LIMIT %s OFFSET %s",
        (result, result, each_word(inspector), limit, offset),
    ).fetchall()


def search_inspections(conn: Conn, permit_number: str, result: str, *, limit: int) -> list[Row]:
    """Inspections by permit and result, newest first."""
    return conn.execute(
        "SELECT p.permit_number, p.property_address, i.inspection_type, i.scheduled_date, i.inspector, i.result, i.notes, i.id, i.awaiting_confirmation "
        "FROM permit_inspections i JOIN permits p ON p.id = i.permit_id "
        "WHERE (%s = '' OR UPPER(p.permit_number) = UPPER(%s)) "
        "AND (%s = '' OR LOWER(i.result) = %s) ORDER BY i.id DESC LIMIT %s",
        (permit_number, permit_number, result, result, limit),
    ).fetchall()


# ------------------------------------------------------------------ parcels


def parcels_in_order(conn: Conn, text: str, *, by_owner: bool) -> list[Row]:
    """The first 100 parcels by parcel ID. Only staff may search by owner, or be shown the owner and notes."""
    return conn.execute(
        "SELECT id, parcel_id, address, building_name, suite_name, owner_name, lot, block, section, notes, "
        "       zoning_district, latitude, longitude "
        "FROM permit_parcels "
        "WHERE concat_ws(' ', parcel_id, address, building_name, CASE WHEN %s THEN owner_name END) ILIKE ALL(%s) "
        "ORDER BY parcel_id ASC LIMIT 100",
        (by_owner, each_word(text)),
    ).fetchall()


def search_parcels(conn: Conn, text: str, *, limit: int) -> list[Row]:
    """Parcels by parcel ID, address or owner, newest first, for staff."""
    return conn.execute(
        "SELECT id, parcel_id, address, owner_name, zoning_district FROM permit_parcels "
        "WHERE concat_ws(' ', parcel_id, address, owner_name) ILIKE ALL(%s) ORDER BY id DESC LIMIT %s",
        (each_word(text), limit),
    ).fetchall()


# ------------------------------------------------------------------ contractors


def contractors_in_order(conn: Conn, text: str, status: str, *, limit: int, offset: int) -> list[Row]:
    """The staff list of contractors, whatever their status, by business name."""
    return conn.execute(
        sql.SQL(
            "SELECT {} FROM contractor_licenses "
            "WHERE (%s = '' OR status = %s) "
            "AND concat_ws(' ', license_number, business_name, contact_name, license_type) ILIKE ALL(%s) "
            "ORDER BY business_name ASC, id ASC LIMIT %s OFFSET %s"
        ).format(sql.SQL(_CONTRACTOR_COLS)),
        (status, status, each_word(text), limit, offset),
    ).fetchall()


def search_contractors(conn: Conn, text: str, status: str, *, limit: int) -> list[Row]:
    """Contractors by name, licence number or type, whatever their status, newest first, for staff."""
    return conn.execute(
        "SELECT license_number, business_name, license_type, contact_name, email, phone, license_expires_at, status "
        "FROM contractor_licenses "
        "WHERE concat_ws(' ', business_name, license_number, license_type) ILIKE ALL(%s) "
        "AND (%s = '' OR LOWER(status) = %s) ORDER BY id DESC LIMIT %s",
        (each_word(text), status, status, limit),
    ).fetchall()


# ------------------------------------------------------------------ compliance programs

_COMP_COLS = (
    "id, program_type, property_address, parcel_id, unit_count, owner_name, "
    "local_agent_name, local_agent_phone, local_agent_email, cycle_months, "
    "last_inspected_date, next_inspection_date, last_result, inspector, "
    "certificate_number, status, notes, created_at, updated_at, certificate_override_at"
)


def compliance_programs(conn: Conn, text: str, program_type: str, status: str) -> list[Row]:
    """The staff list, with the next inspection due first."""
    return conn.execute(
        sql.SQL(
            "SELECT {} FROM recurring_compliance_programs "
            "WHERE (%s = '' OR program_type = %s) "
            "AND (%s = '' OR status = %s) "
            "AND concat_ws(' ', property_address, owner_name, local_agent_name, parcel_id, certificate_number) ILIKE ALL(%s) "
            "ORDER BY next_inspection_date ASC NULLS LAST, id DESC"
        ).format(sql.SQL(_COMP_COLS)),
        (program_type, program_type, status, status, each_word(text)),
    ).fetchall()


def search_compliance_programs(conn: Conn, words: list[str], program_type: str, status: str, *, limit: int) -> list[Row]:
    """Programs that match every word, with the next inspection due first. Part of a type's name is enough."""
    where: list[sql.Composable] = [
        sql.SQL("concat_ws(' ', property_address, parcel_id, owner_name, certificate_number, program_type) ILIKE ALL(%s)")
    ]
    params: list = [[containing(word) for word in words]]
    if program_type:
        where.append(sql.SQL("program_type ILIKE ALL(%s)"))
        params.append(each_word(program_type))
    if status:
        where.append(sql.SQL("LOWER(status) = %s"))
        params.append(status)
    return conn.execute(
        sql.SQL(
            "SELECT id, program_type, property_address, parcel_id, unit_count, owner_name, local_agent_name, "
            "cycle_months, last_inspected_date, next_inspection_date, last_result, inspector, certificate_number, status, notes "
            "FROM recurring_compliance_programs WHERE {} ORDER BY next_inspection_date ASC NULLS LAST, id DESC LIMIT %s"
        ).format(sql.SQL(" AND ").join(where)),
        (*params, limit),
    ).fetchall()
