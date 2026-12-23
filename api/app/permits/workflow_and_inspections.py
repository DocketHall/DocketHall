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

"""City Permitting module: public catalog, applications, documents, review, and Permit PDFs."""
"""Core permit catalog, application, review, workflow, inspection, and message routes."""
import json
import logging
import os
import re
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from psycopg import sql
from pydantic import BaseModel, Field

from ..civic_time import city_today
from ..audit import record_audit
from ..auth.roles import has_permission
from ..auth.config import require_not_demo_mode
from ..auth.sessions import require_permission
from ..db import pool
from ..city_calendar.spots import refuse_if_sold_by_spot
from ..mail import send_direct_email, send_notification_email
from ..registry import is_feature_enabled
from .notices import (
    _applicant_notice_allowed,
    _build_payment_context,
    _notify_permit_staff,
    _resolve_applicant_email,
    escrow_notice,
)
from .loading import _check_permit_access, _get_permit_or_404
from .workflow import _maybe_trigger_as_built_pending, _reopen_on_applicant_resubmission
from .models import (
    InspectionIn,
    InspectionPatch,
    PermitMessageIn,
    WorkflowStepIn,
    WorkflowStepPatch,
    _clean_checklist,
    _default_checklist_for,
)
from .schema import (
    INSPECTION_RESULTS,
    WORKFLOW_STATUSES,
)

MAX_PERMIT_DOC_BYTES = int(os.environ.get("MAX_PERMIT_DOC_BYTES", str(50 * 1024 * 1024)))
logger = logging.getLogger(__name__)
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
from . import routes
from .routes import _validate_submission_fields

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


def _sync_assigned_to_from_workflow(conn, permit_id: int) -> None:
    rows = conn.execute(
        "SELECT assigned_to FROM permit_workflow_steps "
        "WHERE permit_id = %s AND status = 'in_progress' AND assigned_to <> '' ORDER BY id ASC",
        (permit_id,),
    ).fetchall()
    unique: list[str] = []
    for (uname,) in rows:
        u = (uname or "").strip()
        if u and u not in unique:
            unique.append(u)
    conn.execute(
        "UPDATE permits SET assigned_to = %s, updated_at = now() WHERE id = %s",
        (", ".join(unique), permit_id),
    )


def _send_review_request_email(
    target_email: str,
    dept_label: str,
    permit: dict,
    actor_username: str,
    message: str = "",
    request: Request | None = None,
    *,
    conn=None,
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
        permit = _get_permit_or_404(conn, permit_id)
        for uid in target_ids:
            target = conn.execute(
                "SELECT id, username, role, title, email FROM users "
                "WHERE id = %s AND is_active = TRUE AND role NOT IN ('applicant', 'read_only')",
                (uid,),
            ).fetchone()
            if not target:
                raise HTTPException(status_code=404, detail=f"Target staff user {uid} not found")
            _, target_username, target_role, target_title, target_email = target
            target_title = (target_title or "").strip()
            target_email = (target_email or "").strip()
            dept_label = target_title or _STAFF_ROLE_LABELS.get(target_role, target_role)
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
                            (dept_label, msg, existing_step[0]),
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
        updated = _get_permit_or_404(conn, permit_id, include_internal=True)
        for target_email, dept_label in email_targets:
            _send_review_request_email(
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
        _get_permit_or_404(conn, permit_id)
        with conn.transaction():
            conn.execute("DELETE FROM permit_watchers WHERE permit_id = %s", (permit_id,))
            if clean_ids:
                valid_rows = conn.execute(
                    "SELECT id FROM users WHERE id = ANY(%s) AND is_active = TRUE "
                    "AND role NOT IN ('applicant', 'read_only')",
                    (clean_ids,),
                ).fetchall()
                valid_ids = [r[0] for r in valid_rows]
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
        return _get_permit_or_404(conn, permit_id, include_internal=True)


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
        _get_permit_or_404(conn, permit_id)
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
                reviewer_email = (u_row[0] or "").strip()
                reviewer_dept = reviewer_dept or (u_row[1] or "").strip() or _STAFF_ROLE_LABELS.get(u_row[2], u_row[2])
        updated = _get_permit_or_404(conn, permit_id, include_internal=has_permission(user, "permits.manage"))
        _notify_permit_staff(
            "permits_activity",
            updated,
            "Workflow Step Added",
            f"Step: {body.step_name.strip()} ({body.status})",
            user["username"],
            request=request,
            conn=conn,
        )
        if reviewer_email:
            _send_review_request_email(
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
            (permit_id, user["username"], f"{row[0]} -> {row[1]}"),
        )
        record_audit(user["username"], "permits.workflow_step_updated", "permits", str(permit_id), f"{row[0]} -> {row[1]}", conn=conn)
        cur_permit = _get_permit_or_404(conn, permit_id)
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
                    (next_row[0],),
                )
                if next_row[1]:
                    u_row = conn.execute(
                        "SELECT email, title, role FROM users "
                        "WHERE username = %s AND is_active = TRUE AND role NOT IN ('applicant', 'read_only')",
                        (next_row[1],),
                    ).fetchone()
                    if u_row:
                        auto_reviewer_email = (u_row[0] or "").strip()
                        auto_reviewer_dept = (next_row[2] or "").strip() or (u_row[1] or "").strip() or _STAFF_ROLE_LABELS.get(u_row[2], u_row[2])
                        auto_reviewer_notes = (next_row[3] or "").strip()
            if cur_permit["status"] == "submitted":
                conn.execute("UPDATE permits SET status = 'under_review', updated_at = now() WHERE id = %s", (permit_id,))
        elif body.status == "in_progress":
            step_info = conn.execute(
                "SELECT assigned_to, department, notes FROM permit_workflow_steps WHERE id = %s",
                (step_id,),
            ).fetchone()
            if step_info and step_info[0]:
                u_row = conn.execute(
                    "SELECT email, title, role FROM users "
                    "WHERE username = %s AND is_active = TRUE AND role NOT IN ('applicant', 'read_only')",
                    (step_info[0],),
                ).fetchone()
                if u_row:
                    auto_reviewer_email = (u_row[0] or "").strip()
                    auto_reviewer_dept = (step_info[1] or "").strip() or (u_row[1] or "").strip() or _STAFF_ROLE_LABELS.get(u_row[2], u_row[2])
                    auto_reviewer_notes = (step_info[2] or "").strip()
        elif body.status == "revisions_required" and cur_permit["status"] in ("submitted", "under_review"):
            conn.execute(
                "UPDATE permits SET status = 'needs_info', updated_at = now(), "
                "review_notes = COALESCE(NULLIF(%s, ''), review_notes) WHERE id = %s",
                (applicant_message, permit_id),
            )
            conn.execute(
                "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
                "VALUES (%s, 'Revisions Required', %s, %s)",
                (permit_id, user["username"], f"Step '{row[0]}' requested revisions" + (f": {applicant_message}" if applicant_message else "")),
            )
            applicant_email = _resolve_applicant_email(conn, cur_permit)
            moved_to_needs_info = True
        _sync_assigned_to_from_workflow(conn, permit_id)
        updated = _get_permit_or_404(conn, permit_id, include_internal=has_permission(user, "permits.manage"))
        _notify_permit_staff(
            "permits_activity",
            updated,
            "Workflow Step Updated",
            f"Step: {row[0]} -> {row[1]}",
            user["username"],
            request=request,
            conn=conn,
        )
        if auto_reviewer_email:
            _send_review_request_email(
                auto_reviewer_email,
                auto_reviewer_dept or row[0],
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
                f"Permit {pnum} requires revisions on step '{row[0]}' before review can continue."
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
                f"Deleted workflow step '{row[0]}' from permit #{permit_id}",
                conn=conn,
            )
        updated = _get_permit_or_404(conn, permit_id, include_internal=has_permission(user, "permits.manage"))
        if row:
            _notify_permit_staff(
                "permits_activity",
                updated,
                "Workflow Step Removed",
                f"Step: {row[0]}",
                user["username"],
                request=request,
                conn=conn,
            )
    return updated


# ------------------------------------------------------------------ inspections
def _require_inspections_enabled() -> None:
    if not is_feature_enabled("permits", "inspections"):
        raise HTTPException(status_code=403, detail="Permit inspections are disabled in Modules -> City Permitting.")


@router.get("/inspections/queue")
def list_inspection_queue(
    result: str = "scheduled",
    inspector: str = "",
    _: dict = Depends(require_permission("permits.manage")),
):
    if not (is_feature_enabled("permits", "inspections") or is_feature_enabled("permits", "field_inspector")):
        raise HTTPException(status_code=403, detail="Permit inspections are disabled in Modules -> City Permitting.")
    res_filter = result.strip().lower()
    insp_filter = f"%{inspector.strip()}%"
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT i.id, i.permit_id, p.permit_number, p.property_address, p.permit_type_name, "
            "       i.inspection_type, i.scheduled_date, i.requested_window, i.inspector, "
            "       i.result, i.notes, i.checklist, i.signature_data, i.signed_by, i.completed_at, i.created_at "
            "FROM permit_inspections i "
            "JOIN permits p ON p.id = i.permit_id "
            "WHERE (%s = '' OR i.result = %s) "
            "AND (%s = '%%' OR i.inspector ILIKE %s) "
            "ORDER BY CASE WHEN i.scheduled_date = '' THEN 1 ELSE 0 END, i.scheduled_date ASC, i.id ASC",
            (res_filter, res_filter, insp_filter, insp_filter),
        ).fetchall()
    return [
        {
            "id": r[0],
            "permit_id": r[1],
            "permit_number": r[2],
            "property_address": r[3],
            "permit_type_name": r[4],
            "inspection_type": r[5],
            "scheduled_date": r[6],
            "requested_window": r[7] or "",
            "inspector": r[8],
            "result": r[9],
            "notes": r[10],
            "checklist": r[11] if isinstance(r[11], list) else [],
            "signature_data": r[12] or "",
            "signed_by": r[13] or "",
            "completed_at": r[14].isoformat() if r[14] else None,
            "created_at": r[15].isoformat() if r[15] else None,
        }
        for r in rows
    ]


_MAX_INSPECTIONS_PER_PERMIT = int(os.environ.get("MAX_INSPECTIONS_PER_PERMIT", "25"))
_MAX_MESSAGES_PER_PERMIT = int(os.environ.get("MAX_MESSAGES_PER_PERMIT", "100"))


@router.post("/{permit_id}/inspections", status_code=201)
def add_inspection(
    permit_id: int,
    body: InspectionIn,
    request: Request,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    _require_inspections_enabled()
    if not body.inspection_type.strip():
        raise HTTPException(status_code=400, detail="Inspection type is required")
    is_mgr = has_permission(user, "permits.manage")
    result = body.result if (is_mgr and body.result in INSPECTION_RESULTS) else "scheduled"
    checklist = _clean_checklist(body.checklist)
    if not checklist:
        checklist = _default_checklist_for(body.inspection_type)
    with pool.connection() as conn, conn.transaction():
        conn.execute("SELECT id FROM permits WHERE id = %s FOR UPDATE", (permit_id,))
        permit = _get_permit_or_404(conn, permit_id)
        _check_permit_access(permit, user)
        if not is_mgr and permit["status"] not in ("approved", "issued"):
            raise HTTPException(
                status_code=400,
                detail="Self-service inspection scheduling is available once a permit is Approved or Issued.",
            )
        if not is_mgr:
            insp_row = conn.execute(
                "SELECT COUNT(*) FROM permit_inspections WHERE permit_id = %s",
                (permit_id,),
            ).fetchone()
            insp_count = insp_row[0] if insp_row else 0
            if isinstance(insp_count, int) and insp_count >= _MAX_INSPECTIONS_PER_PERMIT:
                raise HTTPException(
                    status_code=429,
                    detail=f"Maximum number of inspections per permit reached ({_MAX_INSPECTIONS_PER_PERMIT})",
                )
        applicant_email = _resolve_applicant_email(conn, permit)
        comp_val = sql.SQL("now()") if result in ("passed", "failed", "partial") else sql.SQL("NULL")
        conn.execute(
            sql.SQL(
                "INSERT INTO permit_inspections (permit_id, inspection_type, scheduled_date, requested_window, inspector, result, notes, checklist, completed_at) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, {})"
            ).format(comp_val),
            (
                permit_id,
                body.inspection_type.strip(),
                body.scheduled_date.strip(),
                body.requested_window.strip(),
                body.inspector.strip() if is_mgr else "",
                result,
                body.notes.strip(),
                json.dumps(checklist),
            ),
        )
        conn.execute(
            "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
            "VALUES (%s, %s, %s, %s)",
            (permit_id, "Inspection Scheduled" if result == "scheduled" else f"Inspection {result}", user["username"], body.inspection_type.strip()),
        )
        record_audit(user["username"], "permits.inspection_added", "permits", str(permit_id), f"{body.inspection_type.strip()} ({result})", conn=conn)
        updated = _get_permit_or_404(conn, permit_id, include_internal=is_mgr)
        _notify_permit_staff(
            "permits_activity",
            updated,
            "Inspection Scheduled" if result == "scheduled" else f"Inspection {result.title()}",
            f"Type: {body.inspection_type.strip()}" + (f" ({body.scheduled_date.strip()})" if body.scheduled_date.strip() else ""),
            user["username"],
            request=request,
            conn=conn,
        )
        if is_mgr and applicant_email:
            send_direct_email(
                [applicant_email],
                f"[DocketHall] Inspection {result.title()} — Permit {permit['permit_number']}",
                f"An inspection ({body.inspection_type.strip()}) for permit {permit['permit_number']} ({permit['property_address']}) is {result}"
                + (f" for {body.scheduled_date.strip()}" if body.scheduled_date.strip() else "")
                + ".",
                link_path="/app#my-permits",
                request=request,
                conn=conn,
            )
    return updated


@router.patch("/{permit_id}/inspections/{insp_id}")
def update_inspection(
    permit_id: int,
    insp_id: int,
    body: InspectionPatch,
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    _require_inspections_enabled()
    if body.result is not None and body.result not in INSPECTION_RESULTS:
        raise HTTPException(status_code=400, detail="Invalid inspection result")
    checklist_json = json.dumps(_clean_checklist(body.checklist)) if body.checklist is not None else None
    with pool.connection() as conn, conn.transaction():
        permit = _get_permit_or_404(conn, permit_id)
        before = conn.execute(
            "SELECT result, scheduled_date, requested_window FROM permit_inspections WHERE id = %s AND permit_id = %s FOR UPDATE",
            (insp_id, permit_id),
        ).fetchone()
        applicant_email = _resolve_applicant_email(conn, permit)
        comp_clause = sql.SQL("")
        if body.result in ("passed", "failed", "partial"):
            comp_clause = sql.SQL(", completed_at = COALESCE(completed_at, now())")
        elif body.result in ("scheduled", "cancelled"):
            comp_clause = sql.SQL(", completed_at = NULL")
        row = conn.execute(
            sql.SQL(
                "UPDATE permit_inspections SET "
                "scheduled_date = COALESCE(%s, scheduled_date), "
                "requested_window = COALESCE(%s, requested_window), "
                "inspector = COALESCE(%s, inspector), "
                "result = COALESCE(%s, result), "
                "notes = COALESCE(%s, notes), "
                "checklist = COALESCE(%s::jsonb, checklist), "
                "signature_data = COALESCE(%s, signature_data), "
                "signed_by = COALESCE(%s, signed_by){} "
                "WHERE id = %s AND permit_id = %s RETURNING inspection_type, result, scheduled_date, requested_window"
            ).format(comp_clause),
            (
                body.scheduled_date.strip() if body.scheduled_date is not None else None,
                body.requested_window.strip() if body.requested_window is not None else None,
                body.inspector.strip() if body.inspector is not None else None,
                body.result,
                body.notes.strip() if body.notes is not None else None,
                checklist_json,
                body.signature_data if body.signature_data is not None else None,
                body.signed_by.strip() if body.signed_by is not None else None,
                insp_id,
                permit_id,
            ),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Inspection not found")
        conn.execute(
            "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
            "VALUES (%s, 'Inspection Updated', %s, %s)",
            (permit_id, user["username"], f"{row[0]} -> {row[1]}"),
        )
        record_audit(user["username"], "permits.inspection_updated", "permits", str(permit_id), f"{row[0]} -> {row[1]}", conn=conn)
        if row[1] == "passed":
            _maybe_trigger_as_built_pending(conn, permit_id)
        updated = _get_permit_or_404(conn, permit_id, include_internal=has_permission(user, "permits.manage"))
        _notify_permit_staff(
            "permits_activity",
            updated,
            f"Inspection Updated ({row[1].title()})",
            f"Type: {row[0]} -> {row[1]}",
            user["username"],
            request=request,
            conn=conn,
        )
        # Checklist ticks and notes are saved many times per visit; email only when the outcome or time changes.
        if applicant_email and before and tuple(before) != tuple(row[1:4]):
            send_direct_email(
                [applicant_email],
                f"[DocketHall] Inspection Updated ({row[1].title()}) — Permit {permit['permit_number']}",
                f"Inspection '{row[0]}' for permit {permit['permit_number']} ({permit['property_address']}) is now marked '{row[1]}'"
                + (f" for {row[2]}" + (f" ({row[3]})" if row[3] else "") if row[1] == "scheduled" and row[2] else "")
                + ".",
                link_path="/app#my-permits",
                request=request,
                conn=conn,
            )
    return updated


@router.delete("/{permit_id}/inspections/{insp_id}")
def delete_inspection(
    permit_id: int,
    insp_id: int,
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    require_not_demo_mode("Deleting permit inspections")
    _require_inspections_enabled()
    with pool.connection() as conn, conn.transaction():
        row = conn.execute(
            "DELETE FROM permit_inspections WHERE id = %s AND permit_id = %s RETURNING inspection_type",
            (insp_id, permit_id),
        ).fetchone()
        if row:
            record_audit(
                user["username"],
                "permits.inspection_deleted",
                "permit_inspections",
                insp_id,
                f"Deleted inspection '{row[0]}' from permit #{permit_id}",
                conn=conn,
            )
        updated = _get_permit_or_404(conn, permit_id, include_internal=has_permission(user, "permits.manage"))
        if row:
            _notify_permit_staff(
                "permits_activity",
                updated,
                "Inspection Removed",
                f"Type: {row[0]}",
                user["username"],
                request=request,
                conn=conn,
            )
    return updated


# ------------------------------------------------------------------ messages
@router.post("/{permit_id}/messages", status_code=201)
def post_permit_message(
    permit_id: int,
    body: PermitMessageIn,
    request: Request,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    text = body.body.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Message text is required")
    is_mgr = has_permission(user, "permits.manage")
    internal = bool(body.is_internal and is_mgr)
    with pool.connection() as conn, conn.transaction():
        conn.execute("SELECT id FROM permits WHERE id = %s FOR UPDATE", (permit_id,))
        permit = _get_permit_or_404(conn, permit_id)
        _check_permit_access(permit, user)
        if not is_mgr and permit["status"] in ("denied", "withdrawn", "expired", "closed"):
            raise HTTPException(
                status_code=400,
                detail=f"Cannot post messages on a {permit['status']} permit",
            )
        if not is_mgr:
            msg_row = conn.execute(
                "SELECT COUNT(*) FROM permit_messages WHERE permit_id = %s",
                (permit_id,),
            ).fetchone()
            msg_count = msg_row[0] if msg_row else 0
            if isinstance(msg_count, int) and msg_count >= _MAX_MESSAGES_PER_PERMIT:
                raise HTTPException(
                    status_code=429,
                    detail=f"Maximum number of messages per permit reached ({_MAX_MESSAGES_PER_PERMIT})",
                )
        applicant_email = _resolve_applicant_email(conn, permit)
        conn.execute(
            "INSERT INTO permit_messages (permit_id, sender_username, sender_role, is_internal, body) "
            "VALUES (%s, %s, %s, %s, %s)",
            (permit_id, user["username"], user["role"], internal, text),
        )
        conn.execute(
            "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
            "VALUES (%s, %s, %s, %s)",
            (permit_id, "Internal Note Added" if internal else "Message Sent", user["username"], text[:120]),
        )
        # audit-exempt: two-way permit messaging logged in permit_activity_log
        if not is_mgr:
            _reopen_on_applicant_resubmission(conn, permit_id, user["username"])
        updated = _get_permit_or_404(conn, permit_id, include_internal=is_mgr)
        _notify_permit_staff(
            "permits_activity",
            updated,
            "Internal Note Added" if internal else "New Permit Message",
            text[:300],
            user["username"],
            request=request,
            conn=conn,
        )
        if is_mgr and not internal and applicant_email and user["id"] != permit.get("applicant_user_id"):
            send_direct_email(
                [applicant_email],
                f"[DocketHall] New Message on Permit {permit['permit_number']}",
                f"{user['username']} sent a message regarding permit {permit['permit_number']} ({permit['property_address']}):\n\n{text}",
                link_path="/app#my-permits",
                request=request,
                conn=conn,
            )
    return updated


_RENEWABLE_PERMIT_STATUSES = frozenset({"approved", "issued", "closed", "expired"})


@router.post("/{permit_id}/renew", status_code=201)
def renew_permit(
    permit_id: int,
    request: Request,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    """Clone an existing permit or annual license into a fresh renewal application."""

    with pool.connection() as conn, conn.transaction():
        src = _get_permit_or_404(conn, permit_id)
        _check_permit_access(src, user)
        if (src.get("status") or "").strip().lower() not in _RENEWABLE_PERMIT_STATUSES:
            raise HTTPException(
                status_code=400,
                detail="Only approved, issued, closed, or expired permits can be renewed",
            )
        refuse_if_sold_by_spot(conn, src.get("permit_type_id"))
        conn.execute("SELECT id FROM permits WHERE id = %s FOR UPDATE", (permit_id,))
        existing_renewal = conn.execute(
            "SELECT id, permit_number FROM permits "
            "WHERE renewed_from_id = %s AND status NOT IN ('closed', 'withdrawn', 'expired', 'denied') "
            "LIMIT 1",
            (permit_id,),
        ).fetchone()
        if existing_renewal:
            raise HTTPException(
                status_code=409,
                detail=f"An active renewal ({existing_renewal[1]}) already exists for this permit",
            )
        t_row = conn.execute(
            "SELECT id, name, kind, required_fields, custom_fields, workflow_template, "
            "       pricing_mode, base_fee_cents, state_surcharge_cents, auto_issue_on_payment "
            "FROM permit_types WHERE id = %s AND is_active = TRUE",
            (src.get("permit_type_id"),),
        ).fetchone()
        if not t_row:
            raise HTTPException(status_code=400, detail="Selected permit type is no longer active")
        u_row = conn.execute(
            "SELECT id, name, fee_amount, upfront_fee_cents, escrow_cents FROM permit_uses "
            "WHERE id = %s AND permit_type_id = %s AND is_active = TRUE",
            (src.get("permit_use_id"), src.get("permit_type_id")),
        ).fetchone()
        if not u_row:
            raise HTTPException(status_code=400, detail="Selected permit use is no longer active")

        custom_data = _validate_submission_fields(t_row, src)
        fee_val = u_row[2] or src.get("fee_amount") or ""

        year = city_today(conn).year
        temp_num = f"PRM-{year}-{uuid.uuid4().hex[:8].upper()}"
        row = conn.execute(
            "INSERT INTO permits "
            "(permit_number, applicant_user_id, applicant_username, "
            " permit_type_id, permit_use_id, permit_type_name, permit_use_name, "
            " applicant_name, applicant_email, applicant_phone, "
            " property_address, building_name, suite_name, parcel_id, owner_name, "
            " contractor_id, contractor_name, contractor_license, project_description, estimated_value, "
            " accepted_terms, status, fee_amount, permit_kind, project_name, custom_data, renewed_from_id) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'submitted', %s, %s, %s, %s::jsonb, %s) "
            "RETURNING id",
            (
                temp_num,
                src["applicant_user_id"] or user["id"],
                src["applicant_username"] or user["username"],
                t_row[0],
                u_row[0],
                t_row[1],
                u_row[1],
                src["applicant_name"],
                src["applicant_email"],
                src["applicant_phone"],
                src["property_address"],
                src["building_name"],
                src["suite_name"],
                src["parcel_id"],
                src["owner_name"],
                src.get("contractor_id"),
                src["contractor_name"],
                src["contractor_license"],
                src["project_description"],
                src["estimated_value"],
                bool(src.get("accepted_terms")),
                fee_val,
                t_row[2] or "construction",
                src.get("project_name") or "",
                json.dumps(custom_data),
                permit_id,
            ),
        ).fetchone()
        new_id = row[0]
        final_num = f"PRM-{year}-{new_id:04d}"
        conn.execute(
            "UPDATE permits n SET permit_number = %s, parcel_verified_by = s.parcel_verified_by, "
            "applicant_email_set_by = s.applicant_email_set_by FROM permits s WHERE n.id = %s AND s.id = %s",
            (final_num, new_id, permit_id),
        )
        initial_reviewer_emails = routes._finalize_permit_submission(
            conn,
            new_id,
            t_row,
            u_row,
            user,
            contractor_id=src.get("contractor_id"),
            contractor_license=src.get("contractor_license") or "",
        )
        conn.execute(
            "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
            "VALUES (%s, 'Renewal Submitted', %s, %s)",
            (new_id, user["username"], f"Renewed from {src['permit_number']}"),
        )
        record_audit(user["username"], "permits.renewed", "permits", str(new_id), f"Renewed from {src['permit_number']}", conn=conn)
        result = _get_permit_or_404(conn, new_id, include_internal=has_permission(user, "permits.manage"))
        applicant_email = _resolve_applicant_email(conn, result)
        pay_ctx = _build_payment_context(conn, result)
        for r_email, r_dept in initial_reviewer_emails:
            _send_review_request_email(
                r_email,
                r_dept,
                result,
                user["username"],
                request=request,
                conn=conn,
            )
        send_notification_email(
            "permits_submitted",
            f"[DocketHall] Renewal Application {final_num} (from {src['permit_number']})",
            f"Renewal {final_num} ({t_row[1]} — {u_row[1]}) was submitted by {user['username']}.",
            link_path=f"/app#permits-review/{new_id}",
            request=request,
            conn=conn,
        )
        if applicant_email and _applicant_notice_allowed(applicant_email):
            email_body = (
                f"Your renewal application {final_num} ({t_row[1]} — {u_row[1]}) "
                f"from {src['permit_number']} has been received and is now in 'submitted' status."
            )
            if pay_ctx["payable"]:
                email_body += f"\n\nFee Amount: {result['fee_amount']}"
                if pay_ctx["pay_url"] and not pay_ctx["stripe_enabled"]:
                    email_body += f"\nPay online: {pay_ctx['pay_url']}"
            email_body += escrow_notice(result)
            send_direct_email(
                [applicant_email],
                f"[DocketHall] Renewal Application Received: {final_num}",
                email_body,
                link_path="/app#my-permits",
                request=request,
                conn=conn,
            )
    return result
