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

"""Review steps, resubmission and as-built approval."""
from fastapi import HTTPException
from typing import Any

from .activity import log_activity
from .schema import DEFAULT_LICENSE_WORKFLOW_TEMPLATE, DEFAULT_WORKFLOW_TEMPLATE
from ...auth.staff import staff_who_may
from ...rows import Conn, Row, returned_row

def effective_workflow_template(raw_template: Any, kind: str) -> list[dict]:
    """The steps a new permit starts with: the ones the city set up for its type, or else the default step."""
    steps = [
        {key: str(s.get(key) or "").strip() for key in ("step_name", "department", "assigned_to")}
        for s in (raw_template if isinstance(raw_template, list) else [])
        if isinstance(s, dict) and str(s.get("step_name") or "").strip()
    ]
    return steps or list(DEFAULT_LICENSE_WORKFLOW_TEMPLATE if kind == "annual_license" else DEFAULT_WORKFLOW_TEMPLATE)


OPEN_STEP_STATUSES = ("pending", "in_progress", "revisions_required")


def open_review_steps(permit: dict) -> list[dict]:
    """The steps somebody still has to finish before the permit is approved or issued.

    The default step does not count until it is assigned: approving the permit is that review.
    """
    default = [(s["step_name"], s["department"], s["assigned_to"]) for s in effective_workflow_template(None, permit["permit_kind"])]
    return [
        s for s in permit["workflow_steps"]
        if s["status"] in OPEN_STEP_STATUSES and (s["step_name"], s["department"], s["assigned_to"]) not in default
    ]


def end_open_steps(conn: Conn, permit_id: int) -> None:
    """An issued permit waits for nobody's review."""
    conn.execute(
        "UPDATE permit_workflow_steps SET status = 'na', completed_at = now() WHERE permit_id = %s AND status = ANY(%s)",
        (permit_id, list(OPEN_STEP_STATUSES)),
    )


def seed_permit_workflow_steps(
    conn: Conn, permit_id: int, raw_template: Any, kind: str, *, waits_for_applicant: bool = False
) -> None:
    can_review = {u["username"] for u in staff_who_may(conn, "permits.manage")}
    # A step whose reviewer has left is for whoever takes it.
    steps = [
        {**step, "assigned_to": step["assigned_to"] if step["assigned_to"] in can_review else ""}
        for step in effective_workflow_template(raw_template, kind)
    ]
    first_status = "revisions_required" if waits_for_applicant else "in_progress"
    for idx, step in enumerate(steps):
        status = first_status if idx == 0 else "pending"
        conn.execute(
            "INSERT INTO permit_workflow_steps (permit_id, step_name, department, assigned_to, status) "
            "VALUES (%s, %s, %s, %s, %s)",
            (permit_id, step["step_name"], step["department"], step["assigned_to"], status),
        )
    if steps and steps[0].get("assigned_to"):
        conn.execute(
            "UPDATE permits SET assigned_to = %s WHERE id = %s AND assigned_to = ''",
            (steps[0]["assigned_to"], permit_id),
        )


def resume_steps_after_revisions(conn: Conn, permit_id: int) -> None:
    """The steps that asked for changes go on, and the permit is assigned to the first of their reviewers."""
    rev_rows = conn.execute(
        "UPDATE permit_workflow_steps SET status = 'in_progress', completed_at = NULL "
        "WHERE permit_id = %s AND status = 'revisions_required' "
        "RETURNING assigned_to",
        (permit_id,),
    ).fetchall()
    first_assignee = next((r["assigned_to"] for r in rev_rows if r["assigned_to"]), "")
    if first_assignee:
        conn.execute("UPDATE permits SET assigned_to = %s WHERE id = %s", (first_assignee, permit_id))


def clear_answered_request(conn: Conn, permit_id: int, actor_username: str) -> None:
    """Take a request for changes off the permit once the application has moved on. The history keeps its words.

    Left there, "please add plans" would show on the permit, and print on it, long after the plans arrived.
    """
    asked = returned_row(conn.execute("SELECT review_notes FROM permits WHERE id = %s", (permit_id,)))["review_notes"]
    if not asked:
        return
    conn.execute("UPDATE permits SET review_notes = '' WHERE id = %s", (permit_id,))
    log_activity(conn, permit_id, "Change Request Closed", actor_username, asked)


_AS_BUILT_ROLE_LABELS = {
    "building_inspector": "Building Inspector",
    "city_engineer": "City Engineer",
    "zoning_admin": "Zoning Admin",
    "clerk": "clerk",
}


def as_built_approvers(conn: Conn, approver_role: str) -> list[Row]:
    """The staff whose job is to decide on as-built drawings of this kind."""
    key = approver_role.strip().lower() or "city_engineer"
    return [
        u for u in staff_who_may(conn, "permits.manage")
        if key.replace("_", " ") in (u["title"] or "").lower() or (key == "clerk" and u["role"] in ("admin", "admin_staff"))
    ]


def require_as_built_approver(conn: Conn, permit: dict, user: dict) -> None:
    """Only the permit type's as-built approver, or an administrator, may decide on the drawing."""
    if user.get("role") == "admin":
        return
    role = permit.get("as_built_approver_role") or "city_engineer"
    if user["id"] not in {u["id"] for u in as_built_approvers(conn, role)}:
        raise HTTPException(
            status_code=403,
            detail=f"As-built drawings for this permit type are reviewed by the {_AS_BUILT_ROLE_LABELS.get(role, role)} or an administrator",
        )


def maybe_trigger_as_built_pending(conn: Conn, permit_id: int) -> bool:
    row = conn.execute(
        "SELECT p.as_built_status, pt.requires_as_built "
        "FROM permits p LEFT JOIN permit_types pt ON pt.id = p.permit_type_id "
        "WHERE p.id = %s",
        (permit_id,),
    ).fetchone()
    if not row:
        return False
    cur_ab_status = row["as_built_status"]
    req_ab = row["requires_as_built"]
    if bool(req_ab) and (cur_ab_status or "not_required") == "not_required":
        conn.execute(
            "UPDATE permits SET as_built_status = 'pending_submission', updated_at = now() WHERE id = %s",
            (permit_id,),
        )
        log_activity(conn, permit_id, "As-Built Required", "system", "As-built drawing submission is now required before closing.")
        return True
    return False
