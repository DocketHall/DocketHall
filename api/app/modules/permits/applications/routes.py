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
"""Applying for a permit, saving a draft, and sending it in or back after corrections."""

import json
from fastapi import APIRouter, Depends, HTTPException, Request

from ....values.money import read_cents
from ....audit import record_audit
from ....auth.roles import has_permission
from ....auth.sessions import require_permission
from ....db import pool
from ....db.rows import Conn, Row
from ....saving.two_editors import NOT_NAMED
from ..status.sold_permits import refuse_if_sold_by_module
from ..access import check_permit_access
from ..loading import get_permit_or_404
from ..notices import build_payment_context, notify_permit_staff
from .whose_permit import resolve_applicant_email
from ..fees.totals import permit_payment_received
from ..fees.value_fees import recharge_after_value_change
from ..contractors.licenses import next_contractor_link, refuse_expired_insurance
from ..status.changes import move_permit, reopen_on_applicant_resubmission, withdraw_by_applicant
from ..edits import ask_about_changes, changed_fields, check_changed_details, describe_form_changes, field_names, moved_property, with_answers
from . import queries
from ..catalog.custom_fields import clean_custom_data
from ..models import PermitCreateIn, PermitDraftPatchIn
from .applying import (
    change_draft_prerequisite,
    record_application_corrections,
    refuse_unchanged_resubmission,
    send_submission_emails,
    apply_for_permit,
    finalize_permit_submission,
    require_reply_contact,
    validate_submission_fields,
)
from ..parcels.property_links import link_moved_permit
from ..staff_answers import PermitDetailOut

router = APIRouter()


@router.post("", status_code=201, response_model=PermitDetailOut, response_model_exclude_unset=True)
def create_permit(
    body: PermitCreateIn,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    # audit-exempt: apply_for_permit calls record_audit()
    return apply_for_permit(body, user)


def _lock_editable_draft(conn: Conn, permit_id: int, user: dict) -> dict:
    """Lock the application and return it, if this person may still edit it."""
    locked = conn.execute("SELECT id FROM permits WHERE id = %s FOR UPDATE", (permit_id,)).fetchone()
    if not locked:
        raise HTTPException(status_code=404, detail="Permit not found")
    cur = get_permit_or_404(conn, permit_id)
    check_permit_access(cur, user, "You can only edit your own draft permits")
    if cur["status"] not in ("draft", "needs_info"):
        raise HTTPException(status_code=400, detail="Only drafts and applications the city has asked you to change can be edited")
    return cur


def _chosen_type_and_use(conn: Conn, body: PermitDraftPatchIn, cur: dict, correcting: bool) -> tuple[Row, Row]:
    next_type_id = body.permit_type_id if body.permit_type_id is not None else cur.get("permit_type_id")
    next_use_id = body.permit_use_id if body.permit_use_id is not None else cur.get("permit_use_id")
    if correcting and (next_type_id, next_use_id) != (cur.get("permit_type_id"), cur.get("permit_use_id")):
        raise HTTPException(status_code=409, detail="The permit type and use cannot be changed after submission. Contact the city to correct them.")
    t_row = conn.execute(
        "SELECT id, name, kind FROM permit_types WHERE id = %s AND (is_active = TRUE OR %s)",
        (next_type_id, correcting),
    ).fetchone()
    if not t_row:
        raise HTTPException(status_code=400, detail="Selected permit type not found")
    u_row = conn.execute(
        "SELECT id, name, fee_amount_cents FROM permit_uses WHERE id = %s AND permit_type_id = %s AND (is_active = TRUE OR %s)",
        (next_use_id, next_type_id, correcting),
    ).fetchone()
    if not u_row:
        raise HTTPException(status_code=400, detail="Selected permit use not found")
    return t_row, u_row


def _fee_after_edit(conn: Conn, cur: dict, t_row: Row, u_row: Row, correcting: bool) -> int | None:
    """The fee the edited application carries. A recorded payment fixes its type, use and fee."""
    next_fee = u_row["fee_amount_cents"]
    if permit_payment_received(conn, cur["id"]):
        if t_row["id"] != cur.get("permit_type_id") or u_row["id"] != cur.get("permit_use_id"):
            raise HTTPException(
                status_code=409,
                detail=(
                    "A payment is already recorded on this application, so its permit type and use cannot be changed. "
                    "Contact the city to correct it."
                ),
            )
        next_fee = cur["fee_amount_cents"]
    if correcting:
        next_fee = cur["fee_amount_cents"]  # already assessed; staff change it during review
    return next_fee


def _stripped(value: str | None) -> str | None:
    return value.strip() if value is not None else None


def _write_draft(
    conn: Conn, permit_id: int, body: PermitDraftPatchIn, cur: dict, user: dict, t_row: Row, u_row: Row, next_fee: int | None
) -> None:
    next_email = _stripped(body.applicant_email)
    email_changed = next_email is not None and next_email != (cur.get("applicant_email") or "")

    next_cid, next_cname, next_clicense = next_contractor_link(conn, body, cur, user)
    next_custom = clean_custom_data(with_answers(cur["custom_data"], body.custom_data) or cur["custom_data"])
    conn.execute(
        "UPDATE permits SET "
        "permit_type_id = %s, permit_use_id = %s, permit_type_name = %s, permit_use_name = %s, "
        "permit_kind = %s, fee_amount_cents = %s, "
        "applicant_name = COALESCE(%s, applicant_name), "
        "applicant_email = COALESCE(%s, applicant_email), "
        "applicant_email_set_by = CASE WHEN %s THEN %s ELSE applicant_email_set_by END, "
        "applicant_phone = COALESCE(%s, applicant_phone), "
        "property_address = COALESCE(%s, property_address), "
        "building_name = COALESCE(%s, building_name), "
        "suite_name = COALESCE(%s, suite_name), "
        "parcel_id = COALESCE(%s, parcel_id), "
        "owner_name = COALESCE(%s, owner_name), "
        "contractor_id = %s, contractor_name = %s, contractor_license = %s, "
        "project_description = COALESCE(%s, project_description), "
        "estimated_value_cents = CASE WHEN %s THEN %s ELSE estimated_value_cents END, "
        "project_name = COALESCE(%s, project_name), "
        "accepted_terms = COALESCE(%s, accepted_terms), "
        "custom_data = %s::jsonb, updated_at = now() "
        "WHERE id = %s",
        (
            t_row["id"], u_row["id"], t_row["name"], u_row["name"], t_row["kind"] or "construction", next_fee,
            _stripped(body.applicant_name),
            next_email,
            email_changed, user["username"] if has_permission(user, "permits.manage") else "",
            _stripped(body.applicant_phone),
            _stripped(body.property_address),
            _stripped(body.building_name),
            _stripped(body.suite_name),
            _stripped(body.parcel_id),
            _stripped(body.owner_name),
            next_cid, next_cname, next_clicense,
            _stripped(body.project_description),
            body.estimated_value is not None, read_cents(body.estimated_value),
            _stripped(body.project_name),
            body.accepted_terms,
            json.dumps(next_custom),
            permit_id,
        ),
    )


_DRAFT_AUDIT_FIELDS = (
    "permit_type_name", "permit_use_name", "fee_amount", "applicant_name", "applicant_email", "applicant_phone",
    "property_address", "building_name", "suite_name", "parcel_id", "owner_name", "contractor_id",
    "contractor_name", "contractor_license", "project_description", "estimated_value", "project_name",
    "accepted_terms",
)


def _prerequisite_id(conn: Conn, permit_id: int) -> int | None:
    first = queries.first_prerequisite(conn, permit_id)
    return first["source_permit_id"] if first else None


def _audit_staff_draft_edit(
    conn: Conn, before: dict, after: dict, prerequisite_changed: bool, user: dict
) -> None:
    """Record in the audit log which fields staff changed on an application that is not yet back with them."""
    changes = []
    fields = changed_fields(before, after, _DRAFT_AUDIT_FIELDS)
    if prerequisite_changed:
        fields.append("prerequisite_permit")
    if fields:
        changes.append(f"Application Details Updated ({field_names(fields)})")
    changes += describe_form_changes(before, after)
    if changes:
        record_audit(
            user["username"], "permit.updated", "permits", before["permit_number"],
            f"{before['permit_number']}: {', '.join(changes)}", conn=conn,
        )


@router.patch("/{permit_id}/draft", response_model=PermitDetailOut, response_model_exclude_unset=True)
def update_draft_permit(
    permit_id: int,
    body: PermitDraftPatchIn,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    # audit-exempt: an applicant's own edits are logged in permit_activity_log; staff edits call record_audit()
    with pool.connection() as conn, conn.transaction():
        cur = _lock_editable_draft(conn, permit_id, user)
        is_mgr = has_permission(user, "permits.manage")
        body = ask_about_changes(conn, body, cur, ("permits", cur["permit_number"]) if is_mgr else NOT_NAMED)
        correcting = cur["status"] == "needs_info"
        t_row, u_row = _chosen_type_and_use(conn, body, cur, correcting)
        next_fee = _fee_after_edit(conn, cur, t_row, u_row, correcting)
        check_changed_details(body, cur)
        prerequisite = _prerequisite_id(conn, permit_id)
        _write_draft(conn, permit_id, body, cur, user, t_row, u_row, next_fee)
        if moved_property(cur, get_permit_or_404(conn, permit_id)):
            link_moved_permit(conn, permit_id)
            queries.forget_parcel_check(conn, permit_id)
        if "prerequisite_permit_id" in body.model_fields_set:
            if correcting:
                raise HTTPException(status_code=409, detail="The prerequisite permit cannot be changed after submission. Contact the city to correct it.")
            change_draft_prerequisite(conn, permit_id, body.prerequisite_permit_id, user)
        if correcting:
            changed_to = get_permit_or_404(conn, permit_id).get("contractor_id")
            # One already on the application stays: only naming another is checked here.
            if not is_mgr and changed_to != cur.get("contractor_id"):
                refuse_expired_insurance(conn, changed_to)
            if body.estimated_value is not None and read_cents(body.estimated_value) != cur["estimated_value_cents"]:
                recharge_after_value_change(conn, permit_id, user["username"], by_staff=is_mgr)
            record_application_corrections(conn, cur, get_permit_or_404(conn, permit_id), user["username"])
        if is_mgr:
            after = get_permit_or_404(conn, permit_id)
            _audit_staff_draft_edit(conn, cur, after, prerequisite != _prerequisite_id(conn, permit_id), user)
        return get_permit_or_404(conn, permit_id, include_internal=is_mgr)


@router.post("/{permit_id}/resubmit", response_model=PermitDetailOut, response_model_exclude_unset=True)
def resubmit_corrected_permit(
    permit_id: int,
    request: Request,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    """Send an application back to the city after correcting what it asked for."""
    # audit-exempt: resubmission logged in permit_activity_log
    with pool.connection() as conn, conn.transaction():
        if not conn.execute("SELECT id FROM permits WHERE id = %s FOR UPDATE", (permit_id,)).fetchone():
            raise HTTPException(status_code=404, detail="Permit not found")
        cur = get_permit_or_404(conn, permit_id)
        is_mgr = has_permission(user, "permits.manage")
        check_permit_access(cur, user, "You can only send back your own applications")
        if cur["status"] != "needs_info":
            raise HTTPException(status_code=400, detail="The city has not asked for changes to this application")
        t_row = conn.execute(
            "SELECT id, name, kind, required_fields, custom_fields, pricing_mode FROM permit_types WHERE id = %s",
            (cur.get("permit_type_id"),),
        ).fetchone()
        if t_row:
            validate_submission_fields(t_row, cur)
            require_reply_contact(cur, user)
        if not is_mgr:
            refuse_unchanged_resubmission(conn, cur, user)
        reopen_on_applicant_resubmission(conn, cur, user["username"])
        result = get_permit_or_404(conn, permit_id, include_internal=is_mgr)
        notify_permit_staff(
            "permits_activity",
            result,
            "Applicant Resubmitted",
            "The applicant sent the application back after the city asked for changes.",
            user["username"],
            request=request,
            conn=conn,
        )
    return result


@router.post("/{permit_id}/withdraw", response_model=PermitDetailOut, response_model_exclude_unset=True)
def withdraw_own_application(permit_id: int, request: Request, user: dict = Depends(require_permission("permits.submit"))):
    # audit-exempt: move_permit calls record_audit()
    with pool.connection() as conn, conn.transaction():
        if not conn.execute("SELECT id FROM permits WHERE id = %s FOR UPDATE", (permit_id,)).fetchone():
            raise HTTPException(status_code=404, detail="Permit not found")
        permit = get_permit_or_404(conn, permit_id)
        check_permit_access(permit, user, "You can only withdraw your own applications")
        if has_permission(user, "permits.manage"):
            raise HTTPException(status_code=409, detail="You manage permits, so change the status of this permit in the Permit Review Queue.")
        told = withdraw_by_applicant(conn, permit, user["username"])
        result = get_permit_or_404(conn, permit_id, include_internal=False)
        notify_permit_staff(
            "permits_activity", result, "Applicant Withdrew", "The applicant withdrew the application.",
            user["username"], request=request, conn=conn,
        )
    return {**result, "told": told}


@router.post("/{permit_id}/submit", response_model=PermitDetailOut, response_model_exclude_unset=True)
def submit_draft_permit(
    permit_id: int,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    # audit-exempt: move_permit calls record_audit()
    with pool.connection() as conn, conn.transaction():
        locked = conn.execute("SELECT id FROM permits WHERE id = %s FOR UPDATE", (permit_id,)).fetchone()
        if not locked:
            raise HTTPException(status_code=404, detail="Permit not found")
        cur = get_permit_or_404(conn, permit_id)
        is_mgr = has_permission(user, "permits.manage")
        check_permit_access(cur, user, "You can only submit your own draft permits")
        if cur["status"] != "draft":
            raise HTTPException(status_code=400, detail="Only draft permits can be submitted")

        refuse_if_sold_by_module(conn, cur.get("permit_type_id"))

        t_row = queries.active_type(conn, cur["permit_type_id"])
        if not t_row:
            raise HTTPException(status_code=400, detail="Selected permit type not found")
        u_row = queries.active_use(conn, cur["permit_use_id"], cur["permit_type_id"])
        if not u_row:
            raise HTTPException(status_code=400, detail="Selected permit use not found")

        validate_submission_fields(t_row, cur)
        require_reply_contact(cur, user)
        cid = cur.get("contractor_id")
        if not is_mgr:
            refuse_expired_insurance(conn, cid)
        clicense = cur.get("contractor_license") or ""

        # Its own entry in the history and its own emails follow.
        move_permit(conn, cur, "submitted", user["username"], log=("", ""))
        initial_reviewer_emails = finalize_permit_submission(
            conn, permit_id, t_row, u_row, user,
            value_cents=cur["estimated_value_cents"], contractor_id=cid, contractor_license=clicense,
        )
        result = get_permit_or_404(conn, permit_id, include_internal=is_mgr)
        applicant_email = resolve_applicant_email(conn, result)
        pay_ctx = build_payment_context(conn, result)
        send_submission_emails(
            permit_id,
            result["permit_number"],
            t_row["name"],
            u_row["name"],
            (cur.get("property_address") or "").strip(),
            user,
            result,
            applicant_email,
            pay_ctx,
            initial_reviewer_emails,
            conn=conn,
        )
    return result
