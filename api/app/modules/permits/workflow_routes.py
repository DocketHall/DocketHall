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

"""Sending a permit for review, its watchers and its workflow steps."""
from fastapi import APIRouter, Depends, HTTPException, Request
from psycopg import sql
from pydantic import BaseModel, Field

from ...audit import record_audit
from ...auth.roles import has_permission
from ...auth.config import require_not_demo_mode
from ...auth.sessions import require_permission
from ...db import pool
from ...mail import send_direct_email
from .notices import (
    notify_permit_staff,
    resolve_applicant_email,
)
from .loading import get_permit_or_404
from .models import (
    WorkflowStepIn,
    WorkflowStepPatch,
)
from .schema import WORKFLOW_STATUSES
from ...rows import Conn

router = APIRouter()


class PermitWatchersIn(BaseModel):
    user_ids: list[int] = Field(default_factory=list, max_length=100)


class SendForReviewIn(BaseModel):
    user_id: int | None = None
    user_ids: list[int] = Field(default_factory=list, max_length=100)
    message: str = Field(default="", max_length=20000)
    step_name: str = Field(default="", max_length=500)
    step_id: int | None = None


_STAFF_ROLE_LABELS = {
    "admin": "Admin",
    "admin_staff": "Admin Staff",
    "non_admin_staff": "Staff",
    "council_member": "Council Member",
}


def _sync_assigned_to_from_workflow(conn: Conn, permit_id: int) -> None:
    rows = conn.execute(
        "SELECT assigned_to FROM permit_workflow_steps "
        "WHERE permit_id = %s AND status = 'in_progress' AND assigned_to <> '' ORDER BY id ASC",
        (permit_id,),
    ).fetchall()
    unique: list[str] = []
    for row in rows:
        u = (row["assigned_to"] or "").strip()
        if u and u not in unique:
            unique.append(u)
    conn.execute(
        "UPDATE permits SET assigned_to = %s, updated_at = now() WHERE id = %s",
        (", ".join(unique), permit_id),
    )


def send_review_request_email(
    target_email: str,
    dept_label: str,
    permit: dict,
    actor_username: str,
    message: str = "",
    request: Request | None = None,
    *,
    conn: Conn | None = None,
) -> None:
    if not target_email:
        return
    pnum = permit.get("permit_number") or f"#{permit.get('id')}"
    addr = permit.get("property_address") or ""
    header = f"Permit {pnum} ({addr})" if addr else f"Permit {pnum}"
    lines = [
        f"{actor_username} sent {header} to you ({dept_label}) for review.",
    ]
    if message:
        lines.append(f"\nMessage:\n{message}")
    send_direct_email(
        [target_email],
        f"[DocketHall] Permit {pnum} — Review Requested",
        "\n".join(lines),
        link_path=f"/app#permits-review/{permit['id']}",
        request=request,
        conn=conn,
    )


@router.post("/{permit_id}/send-for-review")
def send_permit_for_review(  # noqa: C901, PLR0912
    permit_id: int,
    body: SendForReviewIn,
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    """Route a permit to one or more staff members for review, log an internal message, and email direct links."""
    raw_ids = list(body.user_ids or [])
    if body.user_id is not None:
        raw_ids.append(body.user_id)
    target_ids: list[int] = []
    for uid in raw_ids:
        ival = int(uid)
        if ival not in target_ids:
            target_ids.append(ival)
    if not target_ids:
        raise HTTPException(status_code=400, detail="Select at least one staff member")

    msg = body.message.strip()
    email_targets: list[tuple[str, str]] = []
    recipient_labels: list[str] = []
    with pool.connection() as conn, conn.transaction():
        permit = get_permit_or_404(conn, permit_id)
        for uid in target_ids:
            target = conn.execute(
                "SELECT id, username, role, title, email FROM users "
                "WHERE id = %s AND is_active = TRUE AND role NOT IN ('applicant', 'read_only')",
                (uid,),
            ).fetchone()
            if not target:
                raise HTTPException(status_code=404, detail=f"Target staff user {uid} not found")
            target_username = target["username"]
            target_title = (target["title"] or "").strip()
            target_email = (target["email"] or "").strip()
            dept_label = target_title or _STAFF_ROLE_LABELS.get(target["role"], target["role"])
            step_name = body.step_name.strip() or f"{dept_label} Review"
            recipient_labels.append(f"{dept_label} ({target_username})")
            if target_email:
                email_targets.append((target_email, dept_label))

            if body.step_id is not None and len(target_ids) == 1:
                step_row = conn.execute(
                    "UPDATE permit_workflow_steps SET "
                    "department = %s, assigned_to = %s, status = 'in_progress', "
                    "notes = CASE WHEN %s <> '' THEN %s ELSE notes END, completed_at = NULL "
                    "WHERE id = %s AND permit_id = %s RETURNING id",
                    (dept_label, target_username, msg, msg, body.step_id, permit_id),
                ).fetchone()
                if not step_row:
                    raise HTTPException(status_code=404, detail="Workflow step not found")
            else:
                existing_step = conn.execute(
                    "SELECT id FROM permit_workflow_steps "
                    "WHERE permit_id = %s AND assigned_to = %s AND status = 'in_progress' "
                    "ORDER BY id ASC LIMIT 1",
                    (permit_id, target_username),
                ).fetchone()
                if existing_step:
                    if msg:
                        conn.execute(
                            "UPDATE permit_workflow_steps SET department = %s, notes = %s WHERE id = %s",
                            (dept_label, msg, existing_step["id"]),
                        )
                else:
                    conn.execute(
                        "INSERT INTO permit_workflow_steps (permit_id, step_name, department, assigned_to, status, notes) "
                        "VALUES (%s, %s, %s, %s, 'in_progress', %s)",
                        (permit_id, step_name, dept_label, target_username, msg),
                    )

        _sync_assigned_to_from_workflow(conn, permit_id)
        if permit["status"] == "submitted":
            conn.execute(
                "UPDATE permits SET status = 'under_review', updated_at = now() WHERE id = %s",
                (permit_id,),
            )

        who_str = ", ".join(recipient_labels)
        msg_body = f"[Sent for review to {who_str}]"
        if msg:
            msg_body = f"{msg_body}\n{msg}"
        conn.execute(
            "INSERT INTO permit_messages (permit_id, sender_username, sender_role, is_internal, body) "
            "VALUES (%s, %s, %s, TRUE, %s)",
            (permit_id, user["username"], user["role"], msg_body),
        )
        act_note = f"To {who_str}" + (f": {msg[:100]}" if msg else "")
        conn.execute(
            "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
            "VALUES (%s, 'Sent for Review', %s, %s)",
            (permit_id, user["username"], act_note),
        )
        record_audit(user["username"], "permits.sent_for_review", "permits", str(permit_id), act_note, conn=conn)
        updated = get_permit_or_404(conn, permit_id, include_internal=True)
        for target_email, dept_label in email_targets:
            send_review_request_email(
                target_email,
                dept_label,
                updated,
                user["username"],
                message=msg,
                request=request,
                conn=conn,
            )

    return updated


@router.put("/{permit_id}/watchers")
def update_permit_watchers(
    permit_id: int,
    body: PermitWatchersIn,
    user: dict = Depends(require_permission("permits.manage")),
):
    clean_ids = sorted({int(uid) for uid in body.user_ids})
    with pool.connection() as conn:
        get_permit_or_404(conn, permit_id)
        with conn.transaction():
            conn.execute("DELETE FROM permit_watchers WHERE permit_id = %s", (permit_id,))
            if clean_ids:
                valid_rows = conn.execute(
                    "SELECT id FROM users WHERE id = ANY(%s) AND is_active = TRUE "
                    "AND role NOT IN ('applicant', 'read_only')",
                    (clean_ids,),
                ).fetchall()
                valid_ids = [r["id"] for r in valid_rows]
                for uid in valid_ids:
                    conn.execute(
                        "INSERT INTO permit_watchers (permit_id, user_id, added_by) "
                        "VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
                        (permit_id, uid, user["username"]),
                    )
            else:
                valid_ids = []
            record_audit(
                user["username"],
                "permits.watchers_updated",
                "permits",
                str(permit_id),
                f"Updated watchers ({len(valid_ids)} user(s))",
                conn=conn,
            )
        return get_permit_or_404(conn, permit_id, include_internal=True)


# ------------------------------------------------------------------ workflow steps
@router.post("/{permit_id}/workflow", status_code=201)
def add_workflow_step(
    permit_id: int,
    body: WorkflowStepIn,
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    if body.status not in WORKFLOW_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid workflow status")
    if not body.step_name.strip():
        raise HTTPException(status_code=400, detail="Step name is required")
    with pool.connection() as conn, conn.transaction():
        get_permit_or_404(conn, permit_id)
        done_at = sql.SQL("now()") if body.status in ("approved", "na") else sql.SQL("NULL")
        conn.execute(
            sql.SQL(
                "INSERT INTO permit_workflow_steps (permit_id, step_name, department, assigned_to, status, notes, completed_at) "
                "VALUES (%s, %s, %s, %s, %s, %s, {})"
            ).format(done_at),
            (permit_id, body.step_name.strip(), body.department.strip(), body.assigned_to.strip(), body.status, body.notes.strip()),
        )
        conn.execute(
            "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
            "VALUES (%s, 'Workflow Step Added', %s, %s)",
            (permit_id, user["username"], body.step_name.strip()),
        )
        record_audit(user["username"], "permits.workflow_step_added", "permits", str(permit_id), body.step_name.strip(), conn=conn)
        reviewer_email = ""
        reviewer_dept = body.department.strip()
        if body.status == "in_progress" and body.assigned_to.strip():
            _sync_assigned_to_from_workflow(conn, permit_id)
            u_row = conn.execute(
                "SELECT email, title, role FROM users "
                "WHERE username = %s AND is_active = TRUE AND role NOT IN ('applicant', 'read_only')",
                (body.assigned_to.strip(),),
            ).fetchone()
            if u_row:
                reviewer_email = (u_row["email"] or "").strip()
                reviewer_dept = reviewer_dept or (u_row["title"] or "").strip() or _STAFF_ROLE_LABELS.get(u_row["role"], u_row["role"])
        updated = get_permit_or_404(conn, permit_id, include_internal=has_permission(user, "permits.manage"))
        notify_permit_staff(
            "permits_activity",
            updated,
            "Workflow Step Added",
            f"Step: {body.step_name.strip()} ({body.status})",
            user["username"],
            request=request,
            conn=conn,
        )
        if reviewer_email:
            send_review_request_email(
                reviewer_email,
                reviewer_dept or body.step_name.strip(),
                updated,
                user["username"],
                message=body.notes.strip(),
                request=request,
                conn=conn,
            )
    return updated


@router.patch("/{permit_id}/workflow/{step_id}")
def update_workflow_step(  # noqa: C901, PLR0912, PLR0915
    permit_id: int,
    step_id: int,
    body: WorkflowStepPatch,
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    if body.status is not None and body.status not in WORKFLOW_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid workflow status")
    applicant_email = ""
    applicant_message = (body.applicant_message or "").strip()
    moved_to_needs_info = False
    with pool.connection() as conn, conn.transaction():
        conn.execute("SELECT id FROM permits WHERE id = %s FOR UPDATE", (permit_id,)).fetchone()
        comp_clause = sql.SQL("")
        if body.status in ("approved", "na"):
            comp_clause = sql.SQL(", completed_at = COALESCE(completed_at, now())")
        elif body.status in ("pending", "in_progress", "revisions_required"):
            comp_clause = sql.SQL(", completed_at = NULL")
        row = conn.execute(
            sql.SQL(
                "UPDATE permit_workflow_steps SET "
                "status = COALESCE(%s, status), "
                "assigned_to = COALESCE(%s, assigned_to), "
                "notes = COALESCE(%s, notes){} "
                "WHERE id = %s AND permit_id = %s RETURNING step_name, status"
            ).format(comp_clause),
            (
                body.status,
                body.assigned_to.strip() if body.assigned_to is not None else None,
                body.notes.strip() if body.notes is not None else None,
                step_id,
                permit_id,
            ),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Workflow step not found")
        conn.execute(
            "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
            "VALUES (%s, 'Workflow Updated', %s, %s)",
            (permit_id, user["username"], f"{row['step_name']} -> {row['status']}"),
        )
        record_audit(user["username"], "permits.workflow_step_updated", "permits", str(permit_id), f"{row['step_name']} -> {row['status']}", conn=conn)
        cur_permit = get_permit_or_404(conn, permit_id)
        auto_reviewer_email = ""
        auto_reviewer_dept = ""
        auto_reviewer_notes = ""
        if body.status in ("approved", "na"):
            next_row = conn.execute(
                "SELECT id, assigned_to, department, notes FROM permit_workflow_steps "
                "WHERE permit_id = %s AND id > %s AND status = 'pending' "
                "ORDER BY id ASC LIMIT 1 FOR UPDATE SKIP LOCKED",
                (permit_id, step_id),
            ).fetchone()
            if next_row:
                conn.execute(
                    "UPDATE permit_workflow_steps SET status = 'in_progress' WHERE id = %s",
                    (next_row["id"],),
                )
                if next_row["assigned_to"]:
                    u_row = conn.execute(
                        "SELECT email, title, role FROM users "
                        "WHERE username = %s AND is_active = TRUE AND role NOT IN ('applicant', 'read_only')",
                        (next_row["assigned_to"],),
                    ).fetchone()
                    if u_row:
                        auto_reviewer_email = (u_row["email"] or "").strip()
                        auto_reviewer_dept = (next_row["department"] or "").strip() or (u_row["title"] or "").strip() or _STAFF_ROLE_LABELS.get(u_row["role"], u_row["role"])
                        auto_reviewer_notes = (next_row["notes"] or "").strip()
            if cur_permit["status"] == "submitted":
                conn.execute("UPDATE permits SET status = 'under_review', updated_at = now() WHERE id = %s", (permit_id,))
        elif body.status == "in_progress":
            step_info = conn.execute(
                "SELECT assigned_to, department, notes FROM permit_workflow_steps WHERE id = %s",
                (step_id,),
            ).fetchone()
            if step_info and step_info["assigned_to"]:
                u_row = conn.execute(
                    "SELECT email, title, role FROM users "
                    "WHERE username = %s AND is_active = TRUE AND role NOT IN ('applicant', 'read_only')",
                    (step_info["assigned_to"],),
                ).fetchone()
                if u_row:
                    auto_reviewer_email = (u_row["email"] or "").strip()
                    auto_reviewer_dept = (step_info["department"] or "").strip() or (u_row["title"] or "").strip() or _STAFF_ROLE_LABELS.get(u_row["role"], u_row["role"])
                    auto_reviewer_notes = (step_info["notes"] or "").strip()
        elif body.status == "revisions_required" and cur_permit["status"] in ("submitted", "under_review"):
            conn.execute(
                "UPDATE permits SET status = 'needs_info', updated_at = now(), "
                "review_notes = COALESCE(NULLIF(%s, ''), review_notes) WHERE id = %s",
                (applicant_message, permit_id),
            )
            conn.execute(
                "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
                "VALUES (%s, 'Revisions Required', %s, %s)",
                (permit_id, user["username"], f"Step '{row['step_name']}' requested revisions" + (f": {applicant_message}" if applicant_message else "")),
            )
            applicant_email = resolve_applicant_email(conn, cur_permit)
            moved_to_needs_info = True
        _sync_assigned_to_from_workflow(conn, permit_id)
        updated = get_permit_or_404(conn, permit_id, include_internal=has_permission(user, "permits.manage"))
        notify_permit_staff(
            "permits_activity",
            updated,
            "Workflow Step Updated",
            f"Step: {row['step_name']} -> {row['status']}",
            user["username"],
            request=request,
            conn=conn,
        )
        if auto_reviewer_email:
            send_review_request_email(
                auto_reviewer_email,
                auto_reviewer_dept or row["step_name"],
                updated,
                user["username"],
                message=auto_reviewer_notes,
                request=request,
                conn=conn,
            )
        if moved_to_needs_info and applicant_email:
            pnum = updated.get("permit_number") or f"#{updated.get('id')}"
            send_direct_email(
                [applicant_email],
                f"[DocketHall] Permit {pnum} — Revisions Required",
                f"Permit {pnum} requires revisions on step '{row['step_name']}' before review can continue."
                + (f"\n\nNotes from the city:\n{applicant_message}" if applicant_message else "")
                + "\n\nOpen the application under My Permits to correct it, add documents and send it back.",
                link_path=f"/app/my-permits/{updated['id']}",
                request=request,
                conn=conn,
            )
    return updated


@router.delete("/{permit_id}/workflow/{step_id}")
def delete_workflow_step(
    permit_id: int,
    step_id: int,
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    require_not_demo_mode("Deleting permit workflow steps")
    with pool.connection() as conn, conn.transaction():
        row = conn.execute(
            "DELETE FROM permit_workflow_steps WHERE id = %s AND permit_id = %s RETURNING step_name",
            (step_id, permit_id),
        ).fetchone()
        if row:
            record_audit(
                user["username"],
                "permits.workflow_step_deleted",
                "permit_workflow_steps",
                step_id,
                f"Deleted workflow step '{row['step_name']}' from permit #{permit_id}",
                conn=conn,
            )
        updated = get_permit_or_404(conn, permit_id, include_internal=has_permission(user, "permits.manage"))
        if row:
            notify_permit_staff(
                "permits_activity",
                updated,
                "Workflow Step Removed",
                f"Step: {row['step_name']}",
                user["username"],
                request=request,
                conn=conn,
            )
    return updated
