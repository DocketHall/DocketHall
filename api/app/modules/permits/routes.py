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
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response

from ...refusals import Conflict, NotAllowed, NotFound
from ...values.money import format_cents
from ...registry.file_use import remove_unused_files
from ...values.civic_time import city_timezone, city_today
from ...saving.ask_first import ask_first, ask_to_delete
from ...audit import record_audit
from ...auth.roles import has_permission
from ...auth.config import require_not_demo_mode
from ...auth.sessions import require_permission
from ...answers.csv_utils import MOST_ROWS, Downloaded, csv_download, csv_moment, rows_that_fit
from ...db import pool
from ...messages.mail import send_direct_email
from ...registry import require_public_card_enabled
from .activity import log_activity
from ...messages.told import was_told, who_is_told
from ...text.words import in_sentence
from . import queries
from .catalog.decision_deadline import decide_by, type_days
from .documents.documents import document_category
from .access import check_permit_access
from .loading import get_permit_or_404, summarize_permits
from .applications.whose_permit import resolve_applicant_email
from .fees.totals import permit_payment_received
from .review.workflow import maybe_trigger_as_built_pending, require_as_built_approver
from .models import AsBuiltCriteriaIn, AsBuiltReviewIn, PermitPatchIn
from .review.reviewers import reviewers
from .related_records import type_settings_by_id
from ...answers.paging import Limit, Offset, PAGE_SIZE, Search, cut_page
from .response_models import PermitStatusOut
from .schema import FINISHED_PERMIT_STATUSES
from .edits import edit_permit
from .links import own_permit_link
from ...text.words import words_for, counted
from ...answers import DeletedOut
from .staff_answers import PermitDetailOut, PermitSummaryOut, AssignableStaffOut

router = APIRouter()


@router.get("/public/lookup", dependencies=[Depends(require_public_card_enabled("permits"))], response_model=list[PermitStatusOut], response_model_exclude_unset=True)
def public_permit_lookup(q: Search = ""):
    term = q.strip()
    if len(term) < 2:
        return []
    with pool.connection() as conn:
        rows = queries.public_status_search(conn, term)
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


@router.get("/mine", response_model=list[PermitSummaryOut], response_model_exclude_unset=True)
def list_my_permits(
    response: Response, limit: Limit = PAGE_SIZE, offset: Offset = 0,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    with pool.connection() as conn:
        rows = queries.permits_of(conn, user["id"], limit=limit + 1, offset=offset)
        rows = cut_page(response, rows, limit, offset)
        return summarize_permits(conn, rows, include_internal=has_permission(user, "permits.manage"))


@router.get("/staff-users", response_model=list[AssignableStaffOut], response_model_exclude_unset=True)
def list_permit_staff_users(_: dict = Depends(require_permission("permits.manage"))):
    """The staff who can be asked to review a permit, watch it or make its inspections."""
    with pool.connection() as conn:
        rows = reviewers(conn)
    return [{key: r[key] or "" for key in ("id", "username", "role", "title", "email")} for r in rows]


@router.get("/export.csv", response_class=Response)
def export_permits_csv(
    status: str | None = Query(None, max_length=64),
    q: Search = "",
    user: dict = Depends(require_permission("permits.manage")),
):
    with pool.connection() as conn:
        rows = queries.permits_to_export(conn, status or "", q.strip(), user["username"], limit=MOST_ROWS + 1)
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
            format_cents(r["fee_amount_cents"]), words_for("payment_status", r["payment_status"]), r["assigned_to"],
            csv_moment(r["issued_at"], zone),
            r["expires_at"].isoformat() if r["expires_at"] else "",
            csv_moment(r["submitted_at"], zone),
            decide_by(r, type_days(days.get(r["permit_type_id"])), today, zone) or "",
        ])
    return csv_download("permits_export.csv", lines, cut_short=cut, log=Downloaded(
        user["username"], "permits.export", "permits", "", f"Exported {counted(len(rows), 'permit')} as CSV",
    ))


@router.get("", response_model=list[PermitSummaryOut], response_model_exclude_unset=True)
def list_all_permits(response: Response, _: dict = Depends(require_permission("permits.manage")), limit: Limit = PAGE_SIZE, offset: Offset = 0):
    with pool.connection() as conn:
        rows = queries.received_permits(conn, limit=limit + 1, offset=offset)
        rows = cut_page(response, rows, limit, offset)
        return summarize_permits(conn, rows)


@router.patch("/{permit_id}", response_model=PermitDetailOut, response_model_exclude_unset=True)
def update_permit(
    permit_id: int,
    body: PermitPatchIn,
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    # audit-exempt: edit_permit calls record_audit()
    return edit_permit(permit_id, body, user, request=request)


@router.delete("/{permit_id}", response_model=DeletedOut, response_model_exclude_unset=True)
def delete_permit(permit_id: int, user: dict = Depends(require_permission("permits.submit", "permits.manage"))):
    require_not_demo_mode("Deleting permits")
    with pool.connection() as conn, conn.transaction():
        cur_row = queries.lock_permit_to_delete(conn, permit_id)
        if not cur_row:
            raise NotFound("Permit not found")
        is_mgr = has_permission(user, "permits.manage")
        if is_mgr and permit_payment_received(conn, permit_id):
            raise Conflict(
                "This permit has payments, refunds or escrow on record, which must be kept. "
                "Set its status to Withdrawn or Closed instead of deleting it.",
            )
        if not is_mgr:
            not_theirs = "You can only delete your own draft permits"
            check_permit_access(cur_row, user, not_theirs)
            if cur_row["status"] != "draft":
                raise NotAllowed(not_theirs)
            if permit_payment_received(conn, permit_id):
                raise Conflict("A payment is recorded on this application. Contact the city to cancel it.")
        ask_to_delete(
            f"{'draft' if cur_row['status'] == 'draft' else 'permit'} {cur_row['permit_number']}",
            because=["Its answers, documents, fees and history are deleted too."]
            + (["To keep the record, set its status to Withdrawn or Closed instead."] if is_mgr else []),
        )
        keys = queries.file_keys(conn, permit_id)
        number = queries.delete_permit(conn, permit_id) if is_mgr else queries.delete_draft(conn, permit_id)
        if number is None:
            raise Conflict("Permit could not be deleted in its current state")
        record_audit(user["username"], "permit.deleted", "permits", number, f"Deleted permit {number}", conn=conn)
    remove_unused_files(keys)
    return {"deleted": True, "id": permit_id}


@router.put("/{permit_id}/as-built/criteria", response_model=PermitDetailOut, response_model_exclude_unset=True)
def decide_as_built(
    permit_id: int,
    body: AsBuiltCriteriaIn,
    user: dict = Depends(require_permission("permits.manage")),
):
    """Say which of the city's criteria the project meets, and so whether it needs an as-built drawing."""
    with pool.connection() as conn, conn.transaction():
        if not queries.lock_permit(conn, permit_id):
            raise NotFound("Permit not found")
        cur = get_permit_or_404(conn, permit_id)
        if cur["status"] in ("draft", *FINISHED_PERMIT_STATUSES):
            raise Conflict(f"This permit is {in_sentence('permit_status', cur['status'])}, so nothing is decided about its as-built drawing.")
        # One that the city has since taken out or reworded stays as it was decided.
        met = [criterion for criterion in dict.fromkeys([*cur["as_built_criteria"], *cur["as_built_criteria_met"]]) if criterion in body.met]
        if not cur["as_built_criteria"] or set(body.met) - set(met):
            raise Conflict("The criteria of this kind of permit have changed. Open the permit again.")
        if cur["as_built_status"] == "approved" and not met:
            raise Conflict("The as-built drawing is approved already.")
        queries.set_as_built_criteria_met(conn, permit_id, met)
        if cur["status"] == "issued":
            maybe_trigger_as_built_pending(conn, permit_id)
        note = f"Needed: {'; '.join(met)}" if met else "Not needed: the project meets none of the criteria"
        log_activity(conn, permit_id, "As-Built Decision", user["username"], note)
        record_audit(user["username"], "permits.as_built_decided", "permits", permit_id, f"{cur['permit_number']}: {note}", conn=conn)
        return get_permit_or_404(conn, permit_id)


@router.post("/{permit_id}/as-built/review", response_model=PermitDetailOut, response_model_exclude_unset=True)
def review_as_built(
    permit_id: int,
    body: AsBuiltReviewIn,
    user: dict = Depends(require_permission("permits.manage")),
):
    with pool.connection() as conn, conn.transaction():
        if not queries.lock_permit(conn, permit_id):
            raise NotFound("Permit not found")
        cur = get_permit_or_404(conn, permit_id, include_internal=True)
        require_as_built_approver(cur, user)
        notes_txt = body.notes.strip()
        if body.action == "approve":
            drawings = (d for d in cur["documents"] if not d["is_superseded"])
            if not any(document_category(d["doc_category"]) == "As-Built" for d in drawings):
                raise Conflict("No as-built drawing has been uploaded, so there is nothing to approve.")
            ask_first(
                "permits.approve_as_built", f"Approve the as-built drawing of permit {cur['permit_number']}?",
                because=[
                    who_is_told(conn, [resolve_applicant_email(conn, cur)], "that it is approved"),
                    "The permit can then be closed. To ask for changes later, a new drawing has to be uploaded first.",
                ],
                button="Approve As-Built",
            )
            queries.approve_as_built(conn, permit_id, user["username"])
            log_activity(conn, permit_id, "As-Built Approved", user["username"], notes_txt or "As-built drawing approved.")
            record_audit(user["username"], "permits.as_built_approve", "permits", permit_id, f"Approved As-Built for {cur['permit_number']}", conn=conn)
        else:
            queries.ask_for_new_as_built(conn, permit_id)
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
