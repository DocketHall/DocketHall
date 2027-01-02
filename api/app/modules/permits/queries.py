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


"""The SQL behind the permit lists and lookups, links, messages and imports.

Where a screen and the assistant ask different things, their queries are side by side, so that a change to what
is hidden can be made to both.
"""
from __future__ import annotations

from psycopg import sql
from psycopg.types.json import Jsonb

from ...text.search_words import containing, each_word
from ...db.rows import Conn, Row, returned_row
from ...saving.writes import NOW, insert_row
from ...values.civic_time import CITY_TODAY_SQL
from .catalog.decision_deadline import HAS_DEADLINE_SQL
from .contractors.licenses import _CONTRACTOR_COLS
from .access import PERMIT_COLS, SUBMITTED_AT
from .schema import CITY_ACTION_PERMIT_STATUSES, DECIDED_PERMIT_STATUSES, FINISHED_PERMIT_STATUSES, UNDECIDED_PERMIT_STATUSES

# ------------------------------------------------------------------ permits


def permit_by_number(conn: Conn, number: str) -> Row | None:
    """The permit with this number, in upper or lower case. A draft is found too."""
    return conn.execute(
        "SELECT id, permit_number, permit_type_name, permit_use_name, applicant_name, applicant_email, "
        "applicant_phone, owner_name, property_address, parcel_id, project_description, estimated_value_cents, "
        f"status, fee_amount_cents, payment_status, review_notes, custom_data, planning_data, {SUBMITTED_AT} "
        "FROM permits WHERE UPPER(permit_number) = UPPER(%s)",
        (number,),
    ).fetchone()


def received_permits(conn: Conn, *, limit: int, offset: int) -> list[Row]:
    """The staff list: every application the city has received, so no drafts."""
    return conn.execute(
        sql.SQL(
            "SELECT {} FROM permits WHERE status <> 'draft' ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s"
        ).format(sql.SQL(PERMIT_COLS)),
        (limit, offset),
    ).fetchall()


def search_permits(conn: Conn, text: str, status: str, *, limit: int, oldest_first: bool = False) -> list[Row]:
    """Permits by address, number or type, newest first, for staff. Drafts are left out unless that is the status."""
    return conn.execute(
        sql.SQL(
            "SELECT permit_number, permit_type_name, permit_use_name, property_address, status, fee_amount_cents, {} "
            "FROM permits WHERE concat_ws(' ', property_address, permit_number, permit_type_name) ILIKE ALL(%s) "
            "AND ((%s = '' AND status <> 'draft') OR status = %s) ORDER BY {} LIMIT %s"
        ).format(sql.SQL(SUBMITTED_AT), sql.SQL("submitted_at, id" if oldest_first else "id DESC")),
        (each_word(text), status, status, limit),
    ).fetchall()


def public_status_search(conn: Conn, text: str) -> list[Row]:
    """What anyone may look up about received permits, by number or address."""
    return conn.execute(
        "SELECT permit_number, permit_type_name, permit_use_name, property_address, status, created_at, issued_at "
        "FROM permits "
        "WHERE status <> 'draft' AND concat_ws(' ', permit_number, property_address) ILIKE ALL(%s) "
        "ORDER BY id DESC LIMIT 25",
        (each_word(text),),
    ).fetchall()


def permits_of(conn: Conn, user_id: int, *, limit: int, offset: int) -> list[Row]:
    """The permits this user applied for, drafts too."""
    return conn.execute(
        sql.SQL(
            "SELECT {} FROM permits "
            "WHERE applicant_user_id = %s ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s"
        ).format(sql.SQL(PERMIT_COLS)),
        (user_id, limit, offset),
    ).fetchall()


_ACTIVE_STEP_SQL = (
    "EXISTS (SELECT 1 FROM permit_workflow_steps w WHERE w.permit_id = permits.id AND w.status = 'in_progress' AND {})"
)


def _status_in(statuses: tuple[str, ...]) -> str:
    """A condition with the statuses written in: the queue filters count their %s marks to fill in the user."""
    return "status IN (" + ", ".join(f"'{s}'" for s in statuses) + ")"


# Review-queue filters that are not permit statuses. The browser filters the list it holds in permitQueueFilter.ts,
# and both are tested against tests/fixtures/permit_queue_filters.json.
_QUEUE_FILTER_SQL = {
    "needs_action": _status_in(CITY_ACTION_PERMIT_STATUSES),
    "waiting_on_me": "((" + _ACTIVE_STEP_SQL.format("w.assigned_to = %s") + " AND NOT " + _status_in(FINISHED_PERMIT_STATUSES)
    + ") OR (assigned_to = %s AND NOT " + _status_in(DECIDED_PERMIT_STATUSES) + "))",
    "outstanding_review": _ACTIVE_STEP_SQL.format("(w.department <> '' OR w.assigned_to <> '')")
    + " AND NOT " + _status_in(FINISHED_PERMIT_STATUSES),
    "statutory_clock": HAS_DEADLINE_SQL + " AND " + _status_in(UNDECIDED_PERMIT_STATUSES),
    "expiring": f"expires_at <= {CITY_TODAY_SQL} + 30",
    "annual_license": "permit_kind = 'annual_license'",
}


def permits_to_export(conn: Conn, status: str, text: str, username: str, *, limit: int) -> list[Row]:
    """Received permits that match. `status` is a status, one of the filters of the queue, "all" or empty."""
    clauses = []
    params: list = []
    queue_filter = _QUEUE_FILTER_SQL.get(status)
    if queue_filter:
        clauses.append(sql.SQL("status <> 'draft'"))
        clauses.append(sql.SQL(queue_filter))
        params.extend([username] * queue_filter.count("%s"))
    elif status and status != "all":
        clauses.append(sql.SQL("status = %s"))
        params.append(status)
    else:
        clauses.append(sql.SQL("status <> 'draft'"))
    if text:
        clauses.append(
            sql.SQL(
                "concat_ws(' ', permit_number, permit_type_name, permit_use_name, applicant_name, property_address, parcel_id) ILIKE ALL(%s)"
            )
        )
        params.append(each_word(text))
    return conn.execute(
        sql.SQL(
            "SELECT permit_number, status, permit_type_name, permit_use_name, "
            "       applicant_name, applicant_email, property_address, parcel_id, "
            "       fee_amount_cents, payment_status, assigned_to, issued_at, expires_at, planning_data, permit_type_id, {} "
            "FROM permits WHERE {} ORDER BY created_at DESC, id DESC LIMIT %s"
        ).format(sql.SQL(SUBMITTED_AT), sql.SQL(" AND ").join(clauses)),
        [*params, limit],
    ).fetchall()


def lock_permit(conn: Conn, permit_id: int) -> bool:
    """False when there is no such permit."""
    return conn.execute("SELECT id FROM permits WHERE id = %s FOR UPDATE", (permit_id,)).fetchone() is not None


def lock_permit_to_delete(conn: Conn, permit_id: int) -> Row | None:
    return conn.execute(
        "SELECT id, permit_number, applicant_user_id, status, payment_status FROM permits WHERE id = %s FOR UPDATE",
        (permit_id,),
    ).fetchone()


def delete_permit(conn: Conn, permit_id: int) -> str | None:
    """Its number, or None when there was none to delete."""
    row = conn.execute("DELETE FROM permits WHERE id = %s RETURNING id, permit_number", (permit_id,)).fetchone()
    return row["permit_number"] if row else None


def delete_draft(conn: Conn, permit_id: int) -> str | None:
    """Its number, or None when there was no such draft."""
    row = conn.execute(
        "DELETE FROM permits WHERE id = %s AND status = 'draft' RETURNING id, permit_number",
        (permit_id,),
    ).fetchone()
    return row["permit_number"] if row else None


def set_as_built_criteria_met(conn: Conn, permit_id: int, met: list[str]) -> None:
    """With none of them met, a drawing that was asked for is no longer needed."""
    conn.execute(
        "UPDATE permits SET as_built_criteria_met = %s, as_built_status = CASE WHEN %s THEN as_built_status ELSE 'not_required' END, "
        "updated_at = now() WHERE id = %s",
        (Jsonb(met), bool(met), permit_id),
    )


def approve_as_built(conn: Conn, permit_id: int, username: str) -> None:
    conn.execute(
        "UPDATE permits SET as_built_status = 'approved', "
        "as_built_approved_by = %s, as_built_approved_at = now(), updated_at = now() "
        "WHERE id = %s",
        (username, permit_id),
    )


def ask_for_new_as_built(conn: Conn, permit_id: int) -> None:
    conn.execute(
        "UPDATE permits SET as_built_status = 'revision_requested', "
        "as_built_approved_by = '', as_built_approved_at = NULL, updated_at = now() "
        "WHERE id = %s",
        (permit_id,),
    )


# ------------------------------------------------------------------ links and messages


def count_links(conn: Conn, permit_id: int) -> int:
    return returned_row(conn.execute(
        "SELECT COUNT(*) FROM permit_links WHERE source_permit_id = %s OR target_permit_id = %s",
        (permit_id, permit_id),
    ))[0]


def permit_to_link(conn: Conn, permit_id: int) -> Row | None:
    return conn.execute(
        "SELECT id, applicant_user_id, permit_number FROM permits WHERE id = %s",
        (permit_id,),
    ).fetchone()


def insert_link(conn: Conn, source_id: int, target_id: int, link_type: str, notes: str) -> None:
    conn.execute(
        "INSERT INTO permit_links (source_permit_id, target_permit_id, link_type, notes) "
        "VALUES (%s, %s, %s, %s) ON CONFLICT (source_permit_id, target_permit_id, link_type) DO NOTHING",
        (source_id, target_id, link_type, notes),
    )


def link_of_permit(conn: Conn, permit_id: int, link_id: int) -> Row | None:
    return conn.execute(
        "SELECT id, source_permit_id, target_permit_id, link_type "
        "FROM permit_links WHERE id = %s AND (source_permit_id = %s OR target_permit_id = %s)",
        (link_id, permit_id, permit_id),
    ).fetchone()


def applicant_of(conn: Conn, permit_id: int) -> Row | None:
    return conn.execute(
        "SELECT applicant_user_id FROM permits WHERE id = %s",
        (permit_id,),
    ).fetchone()


def delete_link(conn: Conn, link_id: int) -> None:
    conn.execute("DELETE FROM permit_links WHERE id = %s", (link_id,))


def permits_to_link(conn: Conn, text: str, user_id: int, *, of_everyone: bool) -> list[Row]:
    """The newest permits that match, only those of this user unless `of_everyone`."""
    return conn.execute(
        "SELECT id, permit_number, permit_type_name, permit_use_name, property_address, project_name, status "
        "FROM permits WHERE (%s OR applicant_user_id = %s) "
        "AND concat_ws(' ', permit_number, property_address, project_name, permit_type_name) ILIKE ALL(%s) "
        "ORDER BY id DESC LIMIT 50",
        (of_everyone, user_id, each_word(text)),
    ).fetchall()


def count_messages(conn: Conn, permit_id: int) -> int:
    return returned_row(conn.execute(
        "SELECT COUNT(*) FROM permit_messages WHERE permit_id = %s",
        (permit_id,),
    ))[0]


def insert_message(conn: Conn, permit_id: int, sender: dict, body: str, *, internal: bool) -> None:
    conn.execute(
        "INSERT INTO permit_messages (permit_id, sender_username, sender_role, is_internal, body) "
        "VALUES (%s, %s, %s, %s, %s)",
        (permit_id, sender["username"], sender["role"], internal, body),
    )


# ------------------------------------------------------------------ stored documents


def file_keys(conn: Conn, permit_id: int) -> list[str]:
    rows = conn.execute("SELECT object_key FROM permit_documents WHERE permit_id = %s", (permit_id,)).fetchall()
    return [r["object_key"] for r in rows]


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
        "ORDER BY i.scheduled_date ASC, i.id ASC LIMIT %s OFFSET %s",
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


# ------------------------------------------------------------------ imports from spreadsheets

IMPORTED_CONTRACTOR_COLS = (
    "business_name", "license_type", "contact_name", "email", "phone", "address",
    "license_expires_at", "insurance_expires_at", "status", "license_checked",
)


def parcel_exists(conn: Conn, parcel_id: str) -> bool:
    return conn.execute("SELECT 1 FROM permit_parcels WHERE LOWER(parcel_id) = LOWER(%s)", (parcel_id,)).fetchone() is not None


def save_imported_parcel(conn: Conn, parcel_id: str, cells: dict[str, str]) -> None:
    """Add the parcel, or update the one with this ID. A blank cell, or one that the file lacks, keeps what is stored."""
    conn.execute(
        "INSERT INTO permit_parcels (parcel_id, address, building_name, suite_name, owner_name, lot, block, section, notes) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) "
        "ON CONFLICT (LOWER(parcel_id)) WHERE parcel_id <> '' DO UPDATE SET "
        "address = CASE WHEN EXCLUDED.address <> '' THEN EXCLUDED.address ELSE permit_parcels.address END, "
        "building_name = CASE WHEN EXCLUDED.building_name <> '' THEN EXCLUDED.building_name ELSE permit_parcels.building_name END, "
        "suite_name = CASE WHEN EXCLUDED.suite_name <> '' THEN EXCLUDED.suite_name ELSE permit_parcels.suite_name END, "
        "owner_name = CASE WHEN EXCLUDED.owner_name <> '' THEN EXCLUDED.owner_name ELSE permit_parcels.owner_name END, "
        "lot = CASE WHEN EXCLUDED.lot <> '' THEN EXCLUDED.lot ELSE permit_parcels.lot END, "
        "block = CASE WHEN EXCLUDED.block <> '' THEN EXCLUDED.block ELSE permit_parcels.block END, "
        "section = CASE WHEN EXCLUDED.section <> '' THEN EXCLUDED.section ELSE permit_parcels.section END, "
        "notes = CASE WHEN EXCLUDED.notes <> '' THEN EXCLUDED.notes ELSE permit_parcels.notes END",
        (
            parcel_id,
            cells.get("address", ""),
            cells.get("building_name", ""),
            cells.get("suite_name", ""),
            cells.get("owner_name", ""),
            cells.get("lot", ""),
            cells.get("block", ""),
            cells.get("section", ""),
            cells.get("notes", ""),
        ),
    )


def lock_contractor_numbered(conn: Conn, license_number: str) -> Row | None:
    """What an import may change of the contractor with this license number."""
    columns = sql.SQL(", ").join(map(sql.Identifier, IMPORTED_CONTRACTOR_COLS))
    return conn.execute(
        sql.SQL("SELECT id, {} FROM contractor_licenses WHERE LOWER(license_number) = LOWER(%s) FOR UPDATE").format(columns),
        (license_number,),
    ).fetchone()


def insert_imported_contractor(conn: Conn, values: dict) -> int:
    return insert_row(conn, "contractor_licenses", values)["id"]


def insert_past_permit(conn: Conn, values: dict, *, issued: bool) -> int:
    return insert_row(conn, "permits", {**values, "accepted_terms": True, "issued_at": NOW if issued else None})["id"]


def insert_paid_entry(conn: Conn, permit_id: int, entry_type: str, description: str, cents: int, recorded_by: str) -> None:
    conn.execute(
        "INSERT INTO permit_fee_entries "
        "(permit_id, entry_type, description, amount_cents, recorded_by, status, paid_at) "
        "VALUES (%s, %s, %s, %s, %s, 'paid', now())",
        (permit_id, entry_type, description, cents, recorded_by),
    )
