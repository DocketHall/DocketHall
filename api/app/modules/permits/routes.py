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
"""Looking permits up, listing them, and the staff's edits, deletion and as-built review."""
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from psycopg import sql

from ...file_use import remove_unused_files
from ...search_words import each_word
from ...civic_time import CITY_TODAY_SQL, city_timezone, city_today
from ...ask_first import ask_first, ask_to_delete
from ...audit import record_audit
from ...auth.roles import has_permission
from ...auth.config import require_not_demo_mode
from ...auth.sessions import require_permission
from ...csv_utils import MOST_ROWS, Downloaded, csv_download, csv_moment, rows_that_fit
from ...db import pool
from ...mail import send_direct_email
from ...registry import require_public_card_enabled
from .activity import log_activity
from ...told import was_told, who_is_told
from . import queries
from .decision_deadline import HAS_DEADLINE_SQL, decide_by, type_days
from .documents import document_category
from .loading import _PERMIT_COLS, SUBMITTED_AT, check_permit_access, get_permit_or_404, hydrate_permits
from .whose_permit import resolve_applicant_email
from .fees import permit_payment_received
from .workflow import clear_answered_request, maybe_trigger_as_built_pending, require_as_built_approver
from .status_changes import apply_permit_status_change
from .models import AsBuiltReviewIn, PermitPatchIn, WorkflowStepPatch
from .reviewers import reviewers
from .related_records import type_settings_by_id
from .review_steps import change_step, sync_assigned_to_from_workflow
from .schema import CITY_ACTION_PERMIT_STATUSES, DECIDED_PERMIT_STATUSES, FINISHED_PERMIT_STATUSES, PAYMENT_STATUSES, PERMIT_STATUSES, UNDECIDED_PERMIT_STATUSES
from ...paging import Limit, Offset, PAGE_SIZE, Search, cut_page
from .response_models import PermitStatusOut
from .links import own_permit_link
from .edits import (
    without_paid_status,
    audited_changes,
    confirm_parcel,
    describe_decision_changes,
    describe_detail_changes,
    log_permit_activity,
    save_permit_fields,
    send_permit_update_notices,
)
from ...words import words_for, counted

router = APIRouter()


@router.get("/public/lookup", dependencies=[Depends(require_public_card_enabled("permits"))], response_model=list[PermitStatusOut], response_model_exclude_unset=True)
def public_permit_lookup(q: Search = ""):
    term = q.strip()
    if len(term) < 2:
        return []
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT permit_number, permit_type_name, permit_use_name, property_address, status, created_at, issued_at "
            "FROM permits "
            "WHERE status <> 'draft' AND concat_ws(' ', permit_number, property_address) ILIKE ALL(%s) "
            "ORDER BY id DESC LIMIT 25",
            (each_word(term),),
        ).fetchall()
    return [
        {
            "permit_number": r["permit_number"],
            "permit_type_name": r["permit_type_name"],
            "permit_use_name": r["permit_use_name"],
            "property_address": r["property_address"],
            "status": r["status"],
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
            "issued_at": r["issued_at"].isoformat() if r["issued_at"] else None,
        }
        for r in rows
    ]


@router.get("/mine")
def list_my_permits(
    response: Response, limit: Limit = PAGE_SIZE, offset: Offset = 0,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL(
                "SELECT {} FROM permits "
                "WHERE applicant_user_id = %s ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s"
            ).format(sql.SQL(_PERMIT_COLS)),
            (user["id"], limit + 1, offset),
        ).fetchall()
        rows = cut_page(response, rows, limit, offset)
        return hydrate_permits(conn, rows, include_internal=has_permission(user, "permits.manage"))


@router.get("/staff-users")
def list_permit_staff_users(_: dict = Depends(require_permission("permits.manage"))):
    """The staff who can be asked to review a permit, watch it or make its inspections."""
    with pool.connection() as conn:
        rows = reviewers(conn)
    return [{key: r[key] or "" for key in ("id", "username", "role", "title", "email")} for r in rows]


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


@router.get("/export.csv")
def export_permits_csv(
    status: str | None = Query(None, max_length=64),
    q: Search = "",
    user: dict = Depends(require_permission("permits.manage")),
):
    clauses = []
    params: list = []
    queue_filter = _QUEUE_FILTER_SQL.get(status or "")
    if queue_filter:
        clauses.append(sql.SQL("status <> 'draft'"))
        clauses.append(sql.SQL(queue_filter))
        params.extend([user["username"]] * queue_filter.count("%s"))
    elif status and status != "all":
        clauses.append(sql.SQL("status = %s"))
        params.append(status)
    else:
        clauses.append(sql.SQL("status <> 'draft'"))
    ql = q.strip()
    if ql:
        clauses.append(
            sql.SQL(
                "concat_ws(' ', permit_number, permit_type_name, permit_use_name, applicant_name, property_address, parcel_id) ILIKE ALL(%s)"
            )
        )
        params.append(each_word(ql))
    where_sql = sql.SQL(" AND ").join(clauses)
    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL(
                "SELECT permit_number, status, permit_type_name, permit_use_name, "
                "       applicant_name, applicant_email, property_address, parcel_id, "
                "       fee_amount, payment_status, assigned_to, issued_at, expires_at, planning_data, permit_type_id, {} "
                "FROM permits WHERE {} ORDER BY created_at DESC, id DESC LIMIT %s"
            ).format(sql.SQL(SUBMITTED_AT), where_sql),
            [*params, MOST_ROWS + 1],
        ).fetchall()
        rows, cut = rows_that_fit(rows)
        zone, today = city_timezone(conn), city_today(conn)
        days = type_settings_by_id(conn, list({r["permit_type_id"] for r in rows if r["permit_type_id"] is not None}))
    lines: list[list] = [[
        "Permit Number", "Status", "Permit Type", "Permit Use",
        "Applicant Name", "Applicant Email", "Property Address", "Parcel ID",
        "Fee Amount", "Payment Status", "Assigned To", "Issued At", "Expires At", "Submitted At", "Decide By",
    ]]
    for r in rows:
        lines.append([
            r["permit_number"], words_for("permit_status", r["status"]), r["permit_type_name"], r["permit_use_name"],
            r["applicant_name"], r["applicant_email"], r["property_address"], r["parcel_id"],
            r["fee_amount"], words_for("payment_status", r["payment_status"]), r["assigned_to"],
            csv_moment(r["issued_at"], zone),
            r["expires_at"].isoformat() if r["expires_at"] else "",
            csv_moment(r["submitted_at"], zone),
            decide_by(r, type_days(days.get(r["permit_type_id"])), today, zone) or "",
        ])
    return csv_download("permits_export.csv", lines, cut_short=cut, log=Downloaded(
        user["username"], "permits.export", "permits", "", f"Exported {counted(len(rows), 'permit')} as CSV",
    ))


@router.get("")
def list_all_permits(response: Response, _: dict = Depends(require_permission("permits.manage")), limit: Limit = PAGE_SIZE, offset: Offset = 0):
    with pool.connection() as conn:
        rows = queries.received_permits(conn, limit=limit + 1, offset=offset)
        rows = cut_page(response, rows, limit, offset)
        return hydrate_permits(conn, rows)


@router.patch("/{permit_id}")
def update_permit(
    permit_id: int,
    body: PermitPatchIn,
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    # audit-exempt: edit_permit calls record_audit()
    return edit_permit(permit_id, body, user, request=request)


def edit_permit(permit_id: int, body: PermitPatchIn, user: dict, *, request: Request | None = None) -> dict:
    """Save what staff changed, and tell the applicant and the staff who follow permits."""
    if body.status is not None and body.status not in PERMIT_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid permit status")
    if body.payment_status is not None and body.payment_status not in PAYMENT_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid payment status")

    with pool.connection() as conn, conn.transaction():
        locked = conn.execute("SELECT id FROM permits WHERE id = %s FOR UPDATE", (permit_id,)).fetchone()
        if not locked:
            raise HTTPException(status_code=404, detail="Permit not found")
        cur = get_permit_or_404(conn, permit_id)
        applicant_email = resolve_applicant_email(conn, cur)
        next_status = body.status if body.status is not None else cur["status"]
        body = without_paid_status(body, cur)
        save_permit_fields(conn, permit_id, body, cur, user)
        saved = get_permit_or_404(conn, permit_id)  # before the status change, which has its own audit entry
        notes_changed = body.review_notes is not None and body.review_notes.strip() != cur["review_notes"]
        if body.approves_step is not None:
            change_step(conn, permit_id, body.approves_step, WorkflowStepPatch(status="approved"), user["username"])
            sync_assigned_to_from_workflow(conn, permit_id)
        status_change = None
        if next_status != cur["status"]:
            status_change = apply_permit_status_change(
                conn,
                permit_id,
                next_status,
                user,
                review_notes=body.review_notes if notes_changed else None,
                set_expiration=body.expires_at is None,
                in_history=False,
            )
        changes = confirm_parcel(conn, permit_id, body, cur, user)
        email_changes: list[str] = []
        describe_decision_changes(body, cur, saved, changes, email_changes)
        describe_detail_changes(body, cur, saved, changes, email_changes)
        if notes_changed:
            email_changes.append("Review Notes updated")
        if cur["status"] == "needs_info" and next_status not in ("needs_info", "denied") and not notes_changed:
            clear_answered_request(conn, permit_id, user["username"])
        if next_status == "issued":
            maybe_trigger_as_built_pending(conn, permit_id)
        log_permit_activity(conn, permit_id, body, user, changes, notes_changed)
        edited = audited_changes(changes, status_changed=bool(status_change), notes_changed=notes_changed)
        if edited:
            record_audit(
                user["username"], "permit.updated", "permits", cur["permit_number"],
                f"{cur['permit_number']}: {', '.join(edited)}", conn=conn,
            )
        result = get_permit_or_404(conn, permit_id, include_internal=has_permission(user, "permits.manage"))
        send_permit_update_notices(
            conn, request, body, cur, user, result, status_change, next_status, applicant_email, email_changes
        )
    return result


@router.delete("/{permit_id}")
def delete_permit(permit_id: int, user: dict = Depends(require_permission("permits.submit", "permits.manage"))):
    require_not_demo_mode("Deleting permits")
    with pool.connection() as conn, conn.transaction():
        cur_row = conn.execute(
            "SELECT id, permit_number, applicant_user_id, status, payment_status FROM permits WHERE id = %s FOR UPDATE",
            (permit_id,),
        ).fetchone()
        if not cur_row:
            raise HTTPException(status_code=404, detail="Permit not found")
        is_mgr = has_permission(user, "permits.manage")
        if is_mgr and permit_payment_received(conn, permit_id):
            raise HTTPException(
                status_code=409,
                detail="This permit has payments, refunds or escrow on record, which must be kept. "
                "Set its status to Withdrawn or Closed instead of deleting it.",
            )
        if not is_mgr:
            not_theirs = "You can only delete your own draft permits"
            check_permit_access(cur_row, user, not_theirs)
            if cur_row["status"] != "draft":
                raise HTTPException(status_code=403, detail=not_theirs)
            if permit_payment_received(conn, permit_id):
                raise HTTPException(status_code=409, detail="A payment is recorded on this application. Contact the city to cancel it.")
        ask_to_delete(
            f"{'draft' if cur_row['status'] == 'draft' else 'permit'} {cur_row['permit_number']}",
            because=["Its answers, documents, fees and history are deleted too."]
            + (["To keep the record, set its status to Withdrawn or Closed instead."] if is_mgr else []),
        )
        keys = [
            r["object_key"]
            for r in conn.execute(
                "SELECT object_key FROM permit_documents WHERE permit_id = %s", (permit_id,)
            ).fetchall()
        ]
        if is_mgr:
            row = conn.execute("DELETE FROM permits WHERE id = %s RETURNING id, permit_number", (permit_id,)).fetchone()
        else:
            row = conn.execute(
                "DELETE FROM permits WHERE id = %s AND status = 'draft' RETURNING id, permit_number",
                (permit_id,),
            ).fetchone()
        if not row:
            raise HTTPException(status_code=409, detail="Permit could not be deleted in its current state")
    remove_unused_files(keys)
    record_audit(user["username"], "permit.deleted", "permits", row["permit_number"], f"Deleted permit {row['permit_number']}")
    return {"deleted": True, "id": permit_id}


@router.post("/{permit_id}/as-built/review")
def review_as_built(
    permit_id: int,
    body: AsBuiltReviewIn,
    user: dict = Depends(require_permission("permits.manage")),
):
    with pool.connection() as conn, conn.transaction():
        locked = conn.execute("SELECT id FROM permits WHERE id = %s FOR UPDATE", (permit_id,)).fetchone()
        if not locked:
            raise HTTPException(status_code=404, detail="Permit not found")
        cur = get_permit_or_404(conn, permit_id, include_internal=True)
        require_as_built_approver(cur, user)
        notes_txt = body.notes.strip()
        if body.action == "approve":
            drawings = (d for d in cur["documents"] if not d["is_superseded"])
            if not any(document_category(d["doc_category"]) == "As-Built" for d in drawings):
                raise HTTPException(status_code=409, detail="No as-built drawing has been uploaded, so there is nothing to approve.")
            ask_first(
                "permits.approve_as_built", f"Approve the as-built drawing of permit {cur['permit_number']}?",
                because=[
                    who_is_told(conn, [resolve_applicant_email(conn, cur)], "that it is approved"),
                    "The permit can then be closed. To ask for changes later, a new drawing has to be uploaded first.",
                ],
                button="Approve As-Built",
            )
            conn.execute(
                "UPDATE permits SET as_built_status = 'approved', "
                "as_built_approved_by = %s, as_built_approved_at = now(), updated_at = now() "
                "WHERE id = %s",
                (user["username"], permit_id),
            )
            log_activity(conn, permit_id, "As-Built Approved", user["username"], notes_txt or "As-built drawing approved.")
            record_audit(user["username"], "permits.as_built_approve", "permits", permit_id, f"Approved As-Built for {cur['permit_number']}", conn=conn)
        else:
            conn.execute(
                "UPDATE permits SET as_built_status = 'revision_requested', "
                "as_built_approved_by = '', as_built_approved_at = NULL, updated_at = now() "
                "WHERE id = %s",
                (permit_id,),
            )
            log_activity(
                conn, permit_id, "As-Built Revisions Requested", user["username"], notes_txt or "Revisions requested on as-built drawing.",
            )
            record_audit(user["username"], "permits.as_built_revision", "permits", permit_id, f"Requested As-Built revisions for {cur['permit_number']}", conn=conn)
        updated = get_permit_or_404(conn, permit_id, include_internal=True)
        applicant_email = resolve_applicant_email(conn, updated)
        subj_action = "As-Built Approved" if body.action == "approve" else "As-Built Revisions Requested"
        which = f"your As-Built drawing for permit {updated['permit_number']} ({updated['property_address']})"
        told = (
            f"The city approved {which}. You do not need to do anything more with it." if body.action == "approve"
            else f"The city needs changes to {which}. Correct it, then add the new drawing on the permit's Documents tab."
        )
        sent = bool(applicant_email) and send_direct_email(
            [applicant_email],
            f"{subj_action} — Permit {updated['permit_number']}",
            told + (f"\n\nNotes from the city:\n{notes_txt}" if notes_txt else ""),
            link_path=f"/app{own_permit_link(permit_id)}",
            conn=conn,
        )
        updated["told"] = was_told(applicant_email, sent)
    return updated
