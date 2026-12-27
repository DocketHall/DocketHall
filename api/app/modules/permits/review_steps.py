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

"""Changing the review steps of one permit."""

from fastapi import HTTPException
from psycopg import sql

from ...audit import record_audit
from ...rows import Conn, Row, returned_row
from ...two_editors import ask_before_overwriting
from .activity import log_activity
from .models import WorkflowStepPatch
from .reviewers import require_reviewers
from ...words import in_sentence


def sync_assigned_to_from_workflow(conn: Conn, permit_id: int) -> None:
    rows = conn.execute(
        "SELECT assigned_to FROM permit_workflow_steps "
        "WHERE permit_id = %s AND status = 'in_progress' AND assigned_to <> '' ORDER BY id ASC",
        (permit_id,),
    ).fetchall()
    conn.execute(
        "UPDATE permits SET assigned_to = %s, updated_at = now() WHERE id = %s",
        (", ".join(dict.fromkeys(row["assigned_to"].strip() for row in rows)), permit_id),
    )


def _write_step(conn: Conn, permit_id: int, step_id: int, body: WorkflowStepPatch) -> tuple[Row, Row]:
    """Write the change. Returns the step as it was and as it is now."""
    before = conn.execute(
        "SELECT status, assigned_to, notes FROM permit_workflow_steps WHERE id = %s AND permit_id = %s",
        (step_id, permit_id),
    ).fetchone()
    if not before:
        raise HTTPException(status_code=404, detail="Workflow step not found")
    ask_before_overwriting(conn, "permit_workflow_steps", body.model_dump(exclude_none=True), {"id": step_id}, logged=("permits", permit_id))
    if body.assigned_to is not None and body.assigned_to.strip() != before["assigned_to"]:
        require_reviewers(conn, body.assigned_to.strip())
    comp_clause = sql.SQL("")
    if body.status in ("approved", "na"):
        comp_clause = sql.SQL(", completed_at = COALESCE(completed_at, now())")
    elif body.status:
        comp_clause = sql.SQL(", completed_at = NULL")
    # harmless: the step was just found on this permit by its id, so permit_id adds nothing to this update
    row = returned_row(conn.execute(
        sql.SQL(
            "UPDATE permit_workflow_steps SET "
            "status = COALESCE(%s, status), "
            "assigned_to = COALESCE(%s, assigned_to), "
            "notes = COALESCE(%s, notes){} "
            "WHERE id = %s AND permit_id = %s RETURNING step_name, status, assigned_to, department, notes"
        ).format(comp_clause),
        (
            body.status,
            body.assigned_to.strip() if body.assigned_to is not None else None,
            body.notes.strip() if body.notes is not None else None,
            step_id,
            permit_id,
        ),
    ))
    return before, row


def step_words(status: str) -> str:
    return in_sentence("review_step_status", status)


def _step_change_summary(before: Row, after: Row) -> str:
    """What changed on a step, empty when nothing did. Notes are named as changed, without their text."""
    changes: list[str] = []
    if after["assigned_to"] != before["assigned_to"]:
        changes.append(f"assigned to {after['assigned_to'] or '(nobody)'}")
    if after["notes"] != before["notes"]:
        changes.append("notes changed")
    if not changes and after["status"] == before["status"]:
        return ""
    return "; ".join([f"{after['step_name']} -> {step_words(after['status'])}", *changes])


def change_step(conn: Conn, permit_id: int, step_id: int, body: WorkflowStepPatch, username: str) -> Row:
    """Change one step, and start the next one when it is finished. Returns the step as it is now."""
    before, row = _write_step(conn, permit_id, step_id, body)
    log_activity(conn, permit_id, "Workflow Updated", username, f"{row['step_name']} -> {step_words(row['status'])}")
    changed = _step_change_summary(before, row)
    if changed:
        record_audit(username, "permits.workflow_step_updated", "permits", str(permit_id), changed, conn=conn)
    return row


def start_next_step(conn: Conn, permit_id: int, step_id: int) -> Row | None:
    """Put the next pending step in progress, and return it."""
    next_row = conn.execute(
        "SELECT id, assigned_to, department, notes FROM permit_workflow_steps "
        "WHERE permit_id = %s AND id > %s AND status = 'pending' "  # harmless: the step itself was just finished, so it is not pending
        "ORDER BY id ASC LIMIT 1 FOR UPDATE SKIP LOCKED",
        (permit_id, step_id),
    ).fetchone()
    if next_row:
        conn.execute(
            "UPDATE permit_workflow_steps SET status = 'in_progress' WHERE id = %s",
            (next_row["id"],),
        )
    return next_row
