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

"""The SQL behind applying for a permit. The rules are in applications."""
from __future__ import annotations

import uuid

from ...civic_time import city_today
from ...rows import Conn, Row, returned_row
from ...writes import insert_row
from .schema import FINISHED_PERMIT_STATUSES

# ------------------------------------------------------------------ what can be applied for


def active_type(conn: Conn, type_id: int) -> Row | None:
    return conn.execute(
        "SELECT id, name, kind, required_fields, custom_fields, workflow_template, "
        "       pricing_mode, base_fee_cents, state_surcharge_cents, auto_issue_on_payment "
        "FROM permit_types WHERE id = %s AND is_active = TRUE",
        (type_id,),
    ).fetchone()


def active_use(conn: Conn, use_id: int, type_id: int) -> Row | None:
    return conn.execute(
        "SELECT id, name, fee_amount, fee_formula, upfront_fee_cents, escrow_cents, requires_plans FROM permit_uses "
        "WHERE id = %s AND permit_type_id = %s AND is_active = TRUE",
        (use_id, type_id),
    ).fetchone()


def price_columns(conn: Conn, use_id: int | None) -> Row | None:
    """What an item costs, whether or not it is still offered."""
    return conn.execute("SELECT fee_amount, fee_formula, upfront_fee_cents FROM permit_uses WHERE id = %s", (use_id,)).fetchone()


# ------------------------------------------------------------------ permits


def count_drafts(conn: Conn, user_id: int) -> int:
    return returned_row(conn.execute(
        "SELECT COUNT(*) AS n FROM permits WHERE applicant_user_id = %s AND status = 'draft'", (user_id,)
    ))["n"]


def count_active(conn: Conn, user_id: int) -> int:
    """The user's permits that are not finished, drafts included."""
    return returned_row(conn.execute(
        "SELECT COUNT(*) AS n FROM permits WHERE applicant_user_id = %s "
        "AND status <> ALL(%s)",
        (user_id, list(FINISHED_PERMIT_STATUSES)),
    ))["n"]


def owner_and_project(conn: Conn, permit_id: int) -> Row | None:
    return conn.execute("SELECT applicant_user_id, project_name FROM permits WHERE id = %s", (permit_id,)).fetchone()


def insert_permit(conn: Conn, values: dict) -> int:
    return insert_row(conn, "permits", values)["id"]


def number_until_saved() -> str:
    """A permit's number is made from its id, and a row has to have a number before it has an id."""
    return uuid.uuid4().hex


def give_number(conn: Conn, permit_id: int) -> str:
    number = f"PRM-{city_today(conn).year}-{permit_id:04d}"
    conn.execute("UPDATE permits SET permit_number = %s WHERE id = %s", (number, permit_id))
    return number


def set_quoted_fee(conn: Conn, permit_id: int, fee: str) -> None:
    """Set the fee shown on an unpaid permit whose ledger is empty."""
    conn.execute(
        "UPDATE permits SET fee_amount = %s WHERE id = %s AND payment_status = 'unpaid' "
        "AND NOT EXISTS (SELECT 1 FROM permit_fee_entries e WHERE e.permit_id = permits.id)",
        (fee, permit_id),
    )


def set_escrow_required(conn: Conn, permit_id: int, cents: int) -> None:
    conn.execute("UPDATE permits SET escrow_required_cents = %s WHERE id = %s", (cents, permit_id))


def forget_parcel_check(conn: Conn, permit_id: int) -> None:
    conn.execute("UPDATE permits SET parcel_verified_by = '' WHERE id = %s", (permit_id,))


# ------------------------------------------------------------------ what belongs to a permit


def insert_unpaid_fee(conn: Conn, permit_id: int, category: str, description: str, cents: int, recorded_by: str) -> None:
    conn.execute(
        "INSERT INTO permit_fee_entries "
        "(permit_id, entry_type, category, description, amount_cents, status, recorded_by) "
        "VALUES (%s, 'fee', %s, %s, %s, 'unpaid', %s)",
        (permit_id, category, description, cents, recorded_by),
    )


def answered_since_sent_back(conn: Conn, permit_id: int, username: str) -> bool:
    """Whether this person changed an answer, added or removed a document, or wrote since the city last asked for changes."""
    return conn.execute(
        "SELECT 1 FROM permit_activity_log WHERE permit_id = %s AND actor_username = %s "
        "AND action IN ('Application Corrected', 'Document Uploaded', 'Document Removed', 'Message Sent') "
        "AND id > COALESCE((SELECT max(id) FROM permit_activity_log WHERE permit_id = %s "  # harmless: that entry is no answer itself
        "AND (action = 'Revisions Required' OR strpos(action, 'Status -> needs info') > 0)), 0) LIMIT 1",
        (permit_id, username, permit_id),
    ).fetchone() is not None


def assigned_steps_in_progress(conn: Conn, permit_id: int) -> list[Row]:
    """The steps in progress that name a reviewer."""
    return conn.execute(
        "SELECT assigned_to, department, step_name FROM permit_workflow_steps "
        "WHERE permit_id = %s AND status = 'in_progress' AND assigned_to <> ''",
        (permit_id,),
    ).fetchall()


def link_permits(conn: Conn, source_id: int, target_id: int, link_type: str) -> None:
    conn.execute(
        "INSERT INTO permit_links (source_permit_id, target_permit_id, link_type) "
        "VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
        (source_id, target_id, link_type),
    )


def first_prerequisite(conn: Conn, permit_id: int) -> Row | None:
    return conn.execute(
        "SELECT l.id, l.source_permit_id, p.applicant_user_id FROM permit_links l JOIN permits p ON p.id = l.source_permit_id "
        "WHERE l.target_permit_id = %s AND l.link_type = 'enables' ORDER BY l.id LIMIT 1",
        (permit_id,),
    ).fetchone()


def delete_link(conn: Conn, link_id: int) -> None:
    conn.execute("DELETE FROM permit_links WHERE id = %s", (link_id,))
