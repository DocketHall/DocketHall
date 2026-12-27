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
from ...search_words import containing
from .schema import DEFAULT_LICENSE_WORKFLOW_TEMPLATE, DEFAULT_WORKFLOW_TEMPLATE
from ...audit import record_audit
from ...rows import Conn, returned_row

def _own_steps(raw_template: Any) -> list[dict]:
    """The steps a city set up for a permit type. None means every permit of the type gets the default step."""
    if not isinstance(raw_template, list):
        return []
    return [
        {key: str(s.get(key) or "").strip() for key in ("step_name", "department", "assigned_to")}
        for s in raw_template
        if isinstance(s, dict) and str(s.get("step_name") or "").strip()
    ]


def effective_workflow_template(raw_template: Any, kind: str) -> list[dict]:
    return _own_steps(raw_template) or list(DEFAULT_LICENSE_WORKFLOW_TEMPLATE if kind == "annual_license" else DEFAULT_WORKFLOW_TEMPLATE)


OPEN_STEP_STATUSES = ("pending", "in_progress", "revisions_required")


def open_review_steps(conn: Conn, permit: dict) -> list[dict]:
    """The steps somebody still has to finish before the permit is approved or issued.

    The default step given to a permit of a type without steps of its own does not count until it is assigned:
    approving the permit is that review.
    """
    still_open = [s for s in permit["workflow_steps"] if s["status"] in OPEN_STEP_STATUSES]
    if not still_open:
        return []
    row = conn.execute("SELECT workflow_template FROM permit_types WHERE id = %s", (permit["permit_type_id"],)).fetchone()
    if row and _own_steps(row["workflow_template"]):
        return still_open
    default = [(s["step_name"], s["department"], "") for s in effective_workflow_template(None, permit["permit_kind"])]
    return [s for s in still_open if (s["step_name"], s["department"], s["assigned_to"]) not in default]


def end_open_steps(conn: Conn, permit_id: int) -> None:
    """An issued permit waits for nobody's review."""
    conn.execute(
        "UPDATE permit_workflow_steps SET status = 'na', completed_at = now() WHERE permit_id = %s AND status = ANY(%s)",
        (permit_id, list(OPEN_STEP_STATUSES)),
    )


def seed_permit_workflow_steps(
    conn: Conn, permit_id: int, raw_template: Any, kind: str, *, waits_for_applicant: bool = False
) -> None:
    steps = effective_workflow_template(raw_template, kind)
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


def reopen_on_applicant_resubmission(conn: Conn, permit_id: int, actor_username: str) -> bool:
    """When an applicant sends a needs_info permit back, return it to under_review and resume any revisions_required step."""
    cur_row = conn.execute("SELECT status FROM permits WHERE id = %s", (permit_id,)).fetchone()
    if not cur_row or cur_row["status"] != "needs_info":
        return False
    number = returned_row(conn.execute(
        "UPDATE permits SET status = 'under_review', updated_at = now() WHERE id = %s RETURNING permit_number",
        (permit_id,),
    ))["permit_number"]
    record_audit(
        actor_username, "permit.status_changed", "permits", number,
        f"{number}: needs_info -> under_review (applicant sent it back)", conn=conn,
    )
    rev_rows = conn.execute(
        "UPDATE permit_workflow_steps SET status = 'in_progress', completed_at = NULL "
        "WHERE permit_id = %s AND status = 'revisions_required' "
        "RETURNING assigned_to",
        (permit_id,),
    ).fetchall()
    first_assignee = next((r["assigned_to"] for r in rev_rows if r["assigned_to"]), "")
    if first_assignee:
        conn.execute("UPDATE permits SET assigned_to = %s WHERE id = %s", (first_assignee, permit_id))
    clear_answered_request(conn, permit_id, actor_username)
    log_activity(conn, permit_id, "Applicant Resubmitted", actor_username, "needs_info -> under_review")
    return True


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


def as_built_approver_filter(approver_role: str) -> tuple[str, tuple]:
    """SQL condition and parameters selecting the staff who hold an as-built approver role."""
    key = (approver_role or "city_engineer").strip().lower()
    return (
        "(LOWER(title) LIKE %s OR (%s = 'clerk' AND role IN ('admin', 'admin_staff')))",
        (containing(key.replace("_", " ")), key),
    )


def require_as_built_approver(conn: Conn, permit: dict, user: dict) -> None:
    """Only the permit type's as-built approver, or an administrator, may decide on the drawing."""
    if user.get("role") == "admin":
        return
    role = permit.get("as_built_approver_role") or "city_engineer"
    condition, params = as_built_approver_filter(role)
    if not conn.execute(f"SELECT 1 FROM users WHERE id = %s AND is_active = TRUE AND {condition}", (user["id"], *params)).fetchone():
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
