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

"""The SQL behind workflow steps, watchers and hearings. The rules are in workflow_routes and public_hearing."""
from __future__ import annotations

import json

from ....db.rows import Conn, Row
from ....saving.writes import NOW, insert_row

# ------------------------------------------------------------------ workflow steps


def hand_step_to(conn: Conn, permit_id: int, step_id: int, department: str, username: str, message: str) -> bool:
    """Put the step in progress with this person. An empty message keeps the notes. False when there is no such step."""
    return conn.execute(
        "UPDATE permit_workflow_steps SET "
        "department = %s, assigned_to = %s, status = 'in_progress', "
        "notes = CASE WHEN %s <> '' THEN %s ELSE notes END, completed_at = NULL "
        "WHERE id = %s AND permit_id = %s RETURNING id",
        (department, username, message, message, step_id, permit_id),
    ).fetchone() is not None


def step_in_progress_of(conn: Conn, permit_id: int, username: str) -> int | None:
    row = conn.execute(
        "SELECT id FROM permit_workflow_steps "
        "WHERE permit_id = %s AND assigned_to = %s AND status = 'in_progress' "
        "ORDER BY id ASC LIMIT 1",
        (permit_id, username),
    ).fetchone()
    return row["id"] if row else None


def insert_step_in_progress(conn: Conn, permit_id: int, step_name: str, department: str, username: str, notes: str) -> None:
    conn.execute(
        "INSERT INTO permit_workflow_steps (permit_id, step_name, department, assigned_to, status, notes) "
        "VALUES (%s, %s, %s, %s, 'in_progress', %s)",
        (permit_id, step_name, department, username, notes),
    )


def set_step_notes(conn: Conn, step_id: int, department: str, notes: str) -> None:
    conn.execute(
        "UPDATE permit_workflow_steps SET department = %s, notes = %s WHERE id = %s",
        (department, notes, step_id),
    )


def insert_step(conn: Conn, values: dict, *, completed: bool) -> Row:
    return insert_row(
        conn, "permit_workflow_steps", {**values, "completed_at": NOW if completed else None},
        "step_name, status, assigned_to, department, notes",
    )


def delete_step(conn: Conn, permit_id: int, step_id: int) -> str | None:
    """Its name, or None when there is no such step."""
    row = conn.execute(
        "DELETE FROM permit_workflow_steps WHERE id = %s AND permit_id = %s RETURNING step_name",
        (step_id, permit_id),
    ).fetchone()
    return row["step_name"] if row else None


# ------------------------------------------------------------------ watchers


def remove_watchers(conn: Conn, permit_id: int) -> set[int]:
    """Everyone who watched the permit until now."""
    rows = conn.execute("DELETE FROM permit_watchers WHERE permit_id = %s RETURNING user_id", (permit_id,)).fetchall()
    return {r["user_id"] for r in rows}


def insert_watcher(conn: Conn, permit_id: int, user_id: int, added_by: str) -> None:
    conn.execute(
        "INSERT INTO permit_watchers (permit_id, user_id, added_by) VALUES (%s, %s, %s)",
        (permit_id, user_id, added_by),
    )


# ------------------------------------------------------------------ permits


def set_review_notes(conn: Conn, permit_id: int, notes: str) -> None:
    conn.execute("UPDATE permits SET review_notes = %s WHERE id = %s", (notes, permit_id))


def set_planning_data(conn: Conn, permit_id: int, planning_data: dict) -> None:
    conn.execute(
        "UPDATE permits SET planning_data = %s::jsonb WHERE id = %s",
        (json.dumps(planning_data), permit_id),
    )


def mark_updated(conn: Conn, permit_id: int) -> None:
    conn.execute("UPDATE permits SET updated_at = now() WHERE id = %s", (permit_id,))


# ------------------------------------------------------------------ approvals of other agencies


def agency_approval(conn: Conn, permit_id: int, approval_id: int) -> Row | None:
    return conn.execute(
        "SELECT agency, is_required, received_on, approval_number, expires_on FROM permit_agency_approvals WHERE id = %s AND permit_id = %s",
        (approval_id, permit_id),
    ).fetchone()


def delete_agency_approval(conn: Conn, approval_id: int) -> None:
    conn.execute("DELETE FROM permit_agency_approvals WHERE id = %s", (approval_id,))


# ------------------------------------------------------------------ conditions


def condition(conn: Conn, permit_id: int, condition_id: int) -> Row | None:
    return conn.execute(
        "SELECT kind, description, hold_step, met_on, document_number FROM permit_conditions WHERE id = %s AND permit_id = %s",
        (condition_id, permit_id),
    ).fetchone()


def delete_condition(conn: Conn, condition_id: int) -> None:
    conn.execute("DELETE FROM permit_conditions WHERE id = %s", (condition_id,))
