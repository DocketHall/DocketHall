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
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from ....refusals import NotFound, Refusal
from ....saving.ask_first import ask_to_delete
from ....audit import record_audit
from ....auth.roles import has_permission
from ....auth.config import require_not_demo_mode
from ....auth.sessions import require_permission
from ....db import pool
from ..activity import log_activity
from ..notices import notify_permit_staff
from ....values.field_errors import field_error
from . import queries
from .reviewers import job_of, require_reviewers, reviewer_of_step, reviewers, send_review_request_email
from .review_steps import change_step, start_next_step, step_words, sync_assigned_to_from_workflow
from ..access import basic_permit
from ..loading import get_permit_or_404
from ..queries import insert_message, lock_permit
from ..models import (
    WorkflowStepIn,
    WorkflowStepPatch,
)
from ..schema import REVIEW_PERMIT_STATUSES, WORKFLOW_STATUSES
from ..status.changes import move_permit, notify_permit_status_change, review_started
from ....db.rows import Conn, Row
from ....text.words import counted
from ..staff_answers import PermitDetailOut

router = APIRouter()


class PermitWatchersIn(BaseModel):
    user_ids: list[int] = Field(default_factory=list, max_length=100)


class SendForReviewIn(BaseModel):
    user_id: int | None = None
    user_ids: list[int] = Field(default_factory=list, max_length=100)
    message: str = Field(default="", max_length=20000)
    step_name: str = Field(default="", max_length=500)
    step_id: int | None = None


def _review_targets(body: SendForReviewIn) -> list[int]:
    """The chosen staff members, each once, in the order given."""
    raw_ids = list(body.user_ids or [])
    if body.user_id is not None:
        raw_ids.append(body.user_id)
    target_ids = list(dict.fromkeys(int(uid) for uid in raw_ids))
    if not target_ids:
        raise Refusal("Select at least one staff member")
    return target_ids


def _move_review_step(
    conn: Conn, permit_id: int, step_id: int, dept_label: str, username: str, message: str
) -> None:
    """Give one existing workflow step to this person."""
    if not queries.hand_step_to(conn, permit_id, step_id, dept_label, username, message):
        raise NotFound("Workflow step not found")


def _open_review_step(
    conn: Conn, permit_id: int, step_name: str, dept_label: str, username: str, message: str
) -> None:
    """Add a step for this person, unless one is already in progress; that one gets the message."""
    existing_id = queries.step_in_progress_of(conn, permit_id, username)
    if existing_id is None:
        queries.insert_step_in_progress(conn, permit_id, step_name, dept_label, username, message)
    elif message:
        queries.set_step_notes(conn, existing_id, dept_label, message)


def _record_review_request(conn: Conn, permit_id: int, user: dict, who: str, message: str) -> str:
    """Keep the request as an internal message and in the activity log. Returns the log's note."""
    msg_body = f"[Sent for review to {who}]"
    if message:
        msg_body = f"{msg_body}\n{message}"
    insert_message(conn, permit_id, user, msg_body, internal=True)
    act_note = f"To {who}" + (f": {message[:100]}" if message else "")
    log_activity(conn, permit_id, "Sent for Review", user["username"], act_note)
    return act_note


@router.post("/{permit_id}/send-for-review", response_model=PermitDetailOut, response_model_exclude_unset=True)
def send_permit_for_review(
    permit_id: int,
    body: SendForReviewIn,
    user: dict = Depends(require_permission("permits.manage")),
):
    """Route a permit to one or more staff members for review, log an internal message, and email direct links."""
    target_ids = _review_targets(body)
    msg = body.message.strip()
    email_targets: list[tuple[str, str]] = []
    recipient_labels: list[str] = []
    with pool.connection() as conn, conn.transaction():
        permit = basic_permit(conn, permit_id)
        staff = {u["id"]: u for u in reviewers(conn)}
        if set(target_ids) - set(staff):
            raise field_error("Choose active staff members who can manage permits.", "user_ids")
        for uid in target_ids:
            target_username, target_email = staff[uid]["username"], staff[uid]["email"]
            dept_label = job_of(staff[uid])
            recipient_labels.append(f"{dept_label} ({target_username})")
            if target_email:
                email_targets.append((target_email, dept_label))

            if body.step_id is not None and len(target_ids) == 1:
                _move_review_step(conn, permit_id, body.step_id, dept_label, target_username, msg)
            else:
                step_name = body.step_name.strip() or f"{dept_label} Review"
                _open_review_step(conn, permit_id, step_name, dept_label, target_username, msg)

        sync_assigned_to_from_workflow(conn, permit_id)
        change = review_started(conn, permit, user["username"])

        act_note = _record_review_request(conn, permit_id, user, ", ".join(recipient_labels), msg)
        record_audit(user["username"], "permits.sent_for_review", "permits", str(permit_id), act_note, conn=conn)
        updated = get_permit_or_404(conn, permit_id, include_internal=True)
        if change:
            updated["told"] = notify_permit_status_change(change, conn=conn)
        for target_email, dept_label in email_targets:
            send_review_request_email(
                target_email,
                dept_label,
                updated,
                user["username"],
                message=msg,
                conn=conn,
            )

    return updated


@router.put("/{permit_id}/watchers", response_model=PermitDetailOut, response_model_exclude_unset=True)
def update_permit_watchers(
    permit_id: int,
    body: PermitWatchersIn,
    user: dict = Depends(require_permission("permits.manage")),
):
    clean_ids = sorted({int(uid) for uid in body.user_ids})
    with pool.connection() as conn:
        basic_permit(conn, permit_id)
        with conn.transaction():
            chosen = set(clean_ids) & {u["id"] for u in reviewers(conn)}
            before = queries.remove_watchers(conn, permit_id)
            # Somebody who lost their access since they were chosen is dropped quietly.
            if set(clean_ids) - chosen - before:
                raise field_error("Only active staff members who can manage permits can watch one.", "user_ids")
            for uid in chosen:
                queries.insert_watcher(conn, permit_id, uid, user["username"])
            record_audit(
                user["username"],
                "permits.watchers_updated",
                "permits",
                str(permit_id),
                f"Updated watchers ({counted(len(chosen), 'user')})",
                conn=conn,
            )
        return get_permit_or_404(conn, permit_id, include_internal=True)


# ------------------------------------------------------------------ workflow steps
@router.post(
    "/{permit_id}/workflow", status_code=201, response_model=PermitDetailOut, response_model_exclude_unset=True,
)
def add_workflow_step(
    permit_id: int,
    body: WorkflowStepIn,
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    if body.status not in WORKFLOW_STATUSES:
        raise Refusal("Invalid workflow status")
    with pool.connection() as conn, conn.transaction():
        permit = basic_permit(conn, permit_id)
        require_reviewers(conn, body.assigned_to.strip())
        step = queries.insert_step(conn, {
            "permit_id": permit_id,
            "step_name": body.step_name.strip(),
            "department": body.department.strip(),
            "assigned_to": body.assigned_to.strip(),
            "status": body.status,
            "notes": body.notes.strip(),
        }, completed=body.status in ("approved", "na"))
        log_activity(conn, permit_id, "Workflow Step Added", user["username"], body.step_name.strip())
        record_audit(user["username"], "permits.workflow_step_added", "permits", str(permit_id), body.step_name.strip(), conn=conn)
        reviewer = None
        if step["status"] == "in_progress":
            sync_assigned_to_from_workflow(conn, permit_id)
            reviewer = reviewer_of_step(conn, step)
        change = _follow_step(conn, permit, step, user["username"])
        updated = get_permit_or_404(conn, permit_id, include_internal=has_permission(user, "permits.manage"))
        if change:
            updated["told"] = notify_permit_status_change(change, conn=conn)
        notify_permit_staff(
            "permits_activity",
            updated,
            "Workflow Step Added",
            f"Step: {body.step_name.strip()} ({step_words(body.status)})",
            user["username"],
            request=request,
            conn=conn,
            told=(reviewer.email,) if reviewer else (),
        )
        if reviewer:
            send_review_request_email(
                reviewer.email, reviewer.department, updated, user["username"], message=step["notes"], conn=conn,
            )
    return updated


def _follow_step(conn: Conn, permit: dict, step: Row, username: str, message: str = "") -> dict | None:
    """What a step's new status does to the permit. Returns what to tell the applicant, or None when nothing changed."""
    if step["status"] == "pending":
        return None
    if step["status"] != "revisions_required":
        return review_started(conn, permit, username)
    return _ask_for_revisions(conn, permit, step["step_name"], username, message) if permit["status"] in REVIEW_PERMIT_STATUSES else None


def _ask_for_revisions(conn: Conn, permit: dict, step_name: str, username: str, message: str) -> dict:
    """Send the application back to the applicant. Returns what to tell them."""
    if message:
        queries.set_review_notes(conn, permit["id"], message)
    log = ("Revisions Required", f"Step '{step_name}' requested revisions" + (f": {message}" if message else ""))
    return move_permit(conn, permit, "needs_info", username, log=log, notes=message, step=step_name)


@router.patch("/{permit_id}/workflow/{step_id}", response_model=PermitDetailOut, response_model_exclude_unset=True)
def update_workflow_step(
    permit_id: int,
    step_id: int,
    body: WorkflowStepPatch,
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    # audit-exempt: change_step() calls record_audit()
    if body.status is not None and body.status not in WORKFLOW_STATUSES:
        raise Refusal("Invalid workflow status")
    with pool.connection() as conn, conn.transaction():
        lock_permit(conn, permit_id)
        row = change_step(conn, permit_id, step_id, body, user["username"])
        cur_permit = basic_permit(conn, permit_id)
        mine = None  # the step that somebody now has to review
        if body.status in ("approved", "na"):
            mine = start_next_step(conn, permit_id, step_id)
        elif body.status == "in_progress":
            mine = row
        change = _follow_step(conn, cur_permit, row, user["username"], (body.applicant_message or "").strip()) if body.status else None
        sync_assigned_to_from_workflow(conn, permit_id)
        updated = get_permit_or_404(conn, permit_id, include_internal=has_permission(user, "permits.manage"))
        if change:
            updated["told"] = notify_permit_status_change(change, conn=conn)
        reviewer = reviewer_of_step(conn, mine)
        notify_permit_staff(
            "permits_activity",
            updated,
            "Workflow Step Updated",
            f"Step: {row['step_name']}. New status: {step_words(row['status'])}.",
            user["username"],
            request=request,
            conn=conn,
            told=(reviewer.email,) if reviewer else (),
        )
        if mine and reviewer:
            send_review_request_email(
                reviewer.email, reviewer.department, updated, user["username"], message=mine["notes"], conn=conn,
            )
    return updated


@router.delete("/{permit_id}/workflow/{step_id}", response_model=PermitDetailOut, response_model_exclude_unset=True)
def delete_workflow_step(
    permit_id: int,
    step_id: int,
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    require_not_demo_mode("Deleting permit workflow steps")
    with pool.connection() as conn, conn.transaction():
        step_name = queries.delete_step(conn, permit_id, step_id)
        if step_name is not None:
            # A no, or no answer yet, takes the delete back.
            ask_to_delete(f"the review step {step_name}", because=["Its notes and its decision are deleted too."])
            record_audit(
                user["username"],
                "permits.workflow_step_deleted",
                "permit_workflow_steps",
                step_id,
                f"Deleted workflow step '{step_name}' from permit #{permit_id}",
                conn=conn,
            )
        updated = get_permit_or_404(conn, permit_id, include_internal=has_permission(user, "permits.manage"))
        if step_name is not None:
            notify_permit_staff(
                "permits_activity",
                updated,
                "Workflow Step Removed",
                f"Step: {step_name}",
                user["username"],
                request=request,
                conn=conn,
            )
    return updated
