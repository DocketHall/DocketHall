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

"""What staff change on a permit: saving it, describing it, and telling people."""

from datetime import date
import json
from fastapi import Request
from psycopg import sql

from ...refusals import NotFound, Refusal
from ...saving.ask_first import ask_first
from ...audit import record_audit
from ...auth.roles import has_permission
from ...values.dates import in_words, parse_optional_date
from ...db import pool
from ...values.field_errors import field_error
from ...values.money import format_cents, read_cents, require_plain_amount
from ...values.phone_numbers import validate_optional_phone
from ...messages.told import was_told
from .activity import log_activity
from .applications.queries import forget_parcel_check
from .catalog.decision_deadline import check_dates
from .loading import get_permit_or_404
from .review.planning_data import clean_planning_data
from .notices import (
    build_payment_context,
    notify_permit_staff,
    send_permit_payment_request,
    escrow_notice,
    payment_request_text,
)
from .fees.questions import ask_before_waiving_all
from .fees.ledger import save_fee_entry
from .fees.totals import override_assessed_fee, set_status_without_ledger
from .fees.credit_notices import tell_applicant_of_credit
from .parcels.property_links import link_moved_permit
from .fees.value_fees import recharge_after_value_change
from .contractors.licenses import next_contractor_link, who_does_the_work
from .review.reviewers import require_reviewers
from .review.review_steps import change_step, sync_assigned_to_from_workflow
from .schema import PAYMENT_STATUSES, PERMIT_STATUSES
from .status.changes import apply_permit_status_change, notify_permit_status_change
from .catalog.custom_fields import clean_custom_data
from .models import FeeEntryIn, PermitDraftPatchIn, PermitPatchIn, WorkflowStepPatch, validate_estimate
from .applications.whose_permit import link_counter_applications, resolve_applicant_email
from .review.workflow import clear_answered_request, maybe_trigger_as_built_pending
from .parcels.surveys import file_permit_surveys, surveys_of_property
from ...db.rows import Conn
from ...saving.two_editors import ask_about
from ...text.words import in_sentence


def check_changed_details(body: PermitDraftPatchIn | PermitPatchIn, cur: dict) -> None:
    """Refuse a new phone number or estimated value that cannot be used.

    The forms send the whole application back, so what was stored before these checks is left alone.
    """
    for field, check in (("applicant_phone", validate_optional_phone), ("estimated_value", validate_estimate)):
        value = getattr(body, field)
        if value is None or value.strip() == (cur[field] or "").strip():
            continue
        try:
            check(value)
        except ValueError as exc:
            raise field_error(str(exc), field) from None


def _read_permit_days(body: PermitPatchIn) -> tuple[date | None, date | None]:
    """The expiration date and the assessment final date as typed. None is a blank one, or one that was not sent."""
    return (
        parse_optional_date(body.expires_at, "Expiration date must be YYYY-MM-DD", field="expires_at"),
        parse_optional_date(body.assessment_final_date, "Assessment final date must be YYYY-MM-DD", field="assessment_final_date"),
    )


def _if_new(day: date | None, saved: str | None) -> date | None:
    """The day, when it is not the one the permit has: that one may stay, however old."""
    return day if day and day.isoformat() != saved else None


def without_paid_status(body: PermitPatchIn, cur: dict) -> PermitPatchIn:
    """Refuse to set a permit paid by hand: only recorded payments do that.

    A permit that is already paid may send the word back. It is dropped, so that a fee raised in the same save
    can leave the permit unpaid.
    """
    if body.payment_status != "paid":
        return body
    if cur["payment_status"] != "paid":
        raise field_error(
            "A permit is paid once its recorded payments cover the fee. Record the payment under Fees & Escrow.",
            "payment_status",
        )
    return body.model_copy(update={"payment_status": None})


def _choose_payment_status(conn: Conn, permit_id: int, body: PermitPatchIn, cur: dict, username: str) -> None:
    """Waived means that nothing is owed, so choosing it waives the rest on the ledger. The ledger says when a fee is paid or unpaid.

    It comes last, so that a fee changed in the same save is waived too.
    """
    permit = get_permit_or_404(conn, permit_id)
    if body.payment_status in (None, permit["payment_status"], cur["payment_status"]):
        return
    if body.payment_status == "waived" and (owed := ask_before_waiving_all(conn, permit)):
        waiver = FeeEntryIn.model_validate({"entry_type": "waiver", "description": "Whole fee waived", "amount_dollars": format_cents(owed)})
        save_fee_entry(conn, permit_id, waiver, username, may_issue=body.status in (None, cur["status"]))
        return
    if any(entry["entry_type"] == "fee" for entry in permit["fee_entries"]):
        settled_by = "Remove the waiver" if permit["payment_status"] == "waived" else "Record a refund"
        raise field_error(f"{settled_by} under Fees & Escrow to charge the fee again.", "payment_status")
    set_status_without_ledger(conn, permit_id, body.payment_status)


def ask_about_changes[Sent: (PermitPatchIn, PermitDraftPatchIn)](conn: Conn, body: Sent, cur: dict, logged: tuple[str, str]) -> Sent:
    """Ask before this save replaces what somebody else wrote in the permit since the form was opened.

    The planning details and the answers to the application form are stored as one value each, and compared one by one.
    A form marks them as "custom_data.roof", because an answer can have the name of a detail of the permit.
    Returns what to save: an answer that is a list also has the lines that only the other person changed.
    """
    stored, changes = dict(cur), body.model_dump(exclude_none=True, exclude={"custom_data", "planning_data"})
    for whole, clean in (("custom_data", clean_custom_data), ("planning_data", clean_planning_data)):
        sent = getattr(body, whole, None)
        if sent is not None:
            stored |= {f"{whole}.{name}": value for name, value in (cur[whole] or {}).items()}
            changes |= {f"{whole}.{name}": value for name, value in clean(sent).items() if name in sent}
    save = ask_about(conn, stored, changes, logged, row="permits")
    answers = {
        whole: sent | {name: save[f"{whole}.{name}"] for name in sent if f"{whole}.{name}" in save}
        for whole in ("custom_data", "planning_data") if (sent := getattr(body, whole, None)) is not None
    }
    return body.model_copy(update=answers)


def with_answers(saved: dict | None, sent: dict | None) -> dict | None:
    """All answers after this save. One that was not sent stays: somebody else may have given it since the form was opened."""
    return None if sent is None else {**(saved or {}), **sent}


def save_permit_fields(conn: Conn, permit_id: int, body: PermitPatchIn, cur: dict, user: dict) -> None:
    """Write the edited columns. The caller holds the permit's row lock."""
    check_changed_details(body, cur)
    body = ask_about_changes(conn, body, cur, ("permits", cur["permit_number"]))
    custom, planning = with_answers(cur["custom_data"], body.custom_data), with_answers(cur["planning_data"], body.planning_data)
    expires, final_date = _read_permit_days(body)
    check_dates(
        conn, cur, clean_planning_data(planning) if planning is not None else None, clean_planning_data(cur["planning_data"]),
        expires=_if_new(expires, cur["expires_at"]), final=_if_new(final_date, cur["assessment_final_date"]),
    )
    performed_by, (next_cid, next_cname, next_clicense) = who_does_the_work(
        body.performed_by, cur["performed_by"], next_contractor_link(conn, body, cur, user), cur["permit_kind"],
    )
    exp_clause: sql.Composable = sql.SQL("")
    exp_params: tuple = ()
    if body.expires_at is not None:
        exp_clause, exp_params = sql.SQL(", expires_at = %s"), (expires,)
    email_changed = body.applicant_email is not None and body.applicant_email != (cur.get("applicant_email") or "")
    if body.assessment_final_date is not None:
        conn.execute("UPDATE permits SET assessment_final_date = %s WHERE id = %s", (final_date, permit_id))
    if body.assigned_to is not None and body.assigned_to.strip() != cur["assigned_to"]:
        require_reviewers(conn, *(name.strip() for name in body.assigned_to.split(",")))
    typed_fee = (body.fee_amount or "").strip()
    next_fee = require_plain_amount(typed_fee, "fee_amount") if typed_fee else None
    set_fee = body.fee_amount is not None and next_fee != cur["fee_amount_cents"]
    if set_fee:
        if override_assessed_fee(conn, permit_id, cur["status"], next_fee or 0, user["username"]):
            set_fee = False  # the ledger has set the total
        elif cur["payment_status"] == "paid":
            # No payment is recorded, so a new fee is owed.
            set_status_without_ledger(conn, permit_id, "unpaid")
    conn.execute(
        sql.SQL(
            "UPDATE permits SET "
            "fee_amount_cents = CASE WHEN %s THEN %s ELSE fee_amount_cents END, "
            "review_notes = COALESCE(%s, review_notes), "
            "assigned_to = COALESCE(%s, assigned_to), "
            "applicant_name = COALESCE(%s, applicant_name), "
            "applicant_email = COALESCE(%s, applicant_email), "
            "applicant_email_set_by = CASE WHEN %s THEN %s ELSE applicant_email_set_by END, "
            "applicant_phone = COALESCE(%s, applicant_phone), "
            "property_address = COALESCE(%s, property_address), "
            "building_name = COALESCE(%s, building_name), "
            "suite_name = COALESCE(%s, suite_name), "
            "parcel_id = COALESCE(%s, parcel_id), "
            "owner_name = COALESCE(%s, owner_name), "
            "contractor_id = %s, "
            "contractor_name = %s, "
            "contractor_license = %s, "
            "performed_by = %s, "
            "project_description = COALESCE(%s, project_description), "
            "estimated_value_cents = CASE WHEN %s THEN %s ELSE estimated_value_cents END, "
            "project_name = COALESCE(%s, project_name), "
            "custom_data = COALESCE(%s::jsonb, custom_data), "
            "planning_data = COALESCE(%s::jsonb, planning_data), "
            "reviewed_by = %s, "
            "updated_at = now(){} "
            "WHERE id = %s"
        ).format(exp_clause),
        (
            set_fee, next_fee,
            body.review_notes.strip() if body.review_notes is not None else None,
            body.assigned_to.strip() if body.assigned_to is not None else None,
            body.applicant_name.strip() if body.applicant_name is not None else None,
            body.applicant_email,
            email_changed,
            user["username"],
            body.applicant_phone.strip() if body.applicant_phone is not None else None,
            body.property_address.strip() if body.property_address is not None else None,
            body.building_name.strip() if body.building_name is not None else None,
            body.suite_name.strip() if body.suite_name is not None else None,
            body.parcel_id.strip() if body.parcel_id is not None else None,
            body.owner_name.strip() if body.owner_name is not None else None,
            next_cid,
            next_cname,
            next_clicense,
            performed_by,
            body.project_description.strip() if body.project_description is not None else None,
            body.estimated_value is not None, read_cents(body.estimated_value),
            body.project_name.strip() if body.project_name is not None else None,
            json.dumps(clean_custom_data(custom)) if custom is not None else None,
            json.dumps(clean_planning_data(planning)) if planning is not None else None,
            user["username"],
            *exp_params,
            permit_id,
        ),
    )
    if email_changed:
        link_counter_applications(conn, permit_id=permit_id)
    if body.estimated_value is not None and read_cents(body.estimated_value) != cur["estimated_value_cents"]:
        recharge_after_value_change(conn, permit_id, user["username"], by_staff=True)
    _choose_payment_status(conn, permit_id, body, cur, user["username"])


def _ask_before_confirming(conn: Conn, permit: dict) -> None:
    """Confirming shows the applicant what the city has on file for the property. No screen takes that back."""
    surveys = surveys_of_property(conn, permit["id"])
    parcel, address = (permit["parcel_id"] or "").strip(), (permit["property_address"] or "").strip()
    place = f"parcel {parcel}" if parcel else f"the address {address or '(none given)'}"
    ask_first(
        "permits.confirm_property", f"Confirm the property of permit {permit['permit_number']}?",
        because=[
            f"{permit['applicant_name'] or 'The applicant'} can then see every survey of {place}. On file now: {surveys}.",
            "Confirm it only for the owner, or for someone who works for the owner. This cannot be undone.",
        ],
        button="Confirm Property",
    )


def confirm_parcel(conn: Conn, permit_id: int, body: PermitPatchIn, cur: dict, user: dict) -> list[str]:
    """Record whether the parcel was confirmed, and describe the change."""
    changes: list[str] = []
    now = get_permit_or_404(conn, permit_id)
    confirmed = cur["parcel_verified"]
    if moved_property(cur, now):
        link_moved_permit(conn, permit_id)
        if confirmed:
            # It was confirmed for another property.
            forget_parcel_check(conn, permit_id)
            confirmed = False
            changes.append("Parcel Not Confirmed")
    if body.parcel_verified is not None and body.parcel_verified != confirmed:
        if body.parcel_verified:
            _ask_before_confirming(conn, now)
        conn.execute(
            "UPDATE permits SET parcel_verified_by = %s WHERE id = %s",
            (user["username"] if body.parcel_verified else "", permit_id),
        )
        if body.parcel_verified:
            file_permit_surveys(conn, get_permit_or_404(conn, permit_id), user["username"])
        changes.append("Parcel Confirmed" if body.parcel_verified else "Parcel Not Confirmed")
    return changes


def moved_property(before: dict, after: dict) -> bool:
    """Whether the permit is now for another parcel or address."""
    return any(
        (before[key] or "").strip().lower() != (after[key] or "").strip().lower() for key in ("parcel_id", "property_address")
    )


_DETAIL_FIELDS = (
    "applicant_name", "applicant_email", "applicant_phone", "property_address",
    "building_name", "suite_name", "parcel_id", "owner_name",
    "contractor_id", "contractor_name", "contractor_license", "performed_by", "project_description", "estimated_value",
    "project_name",
)


def changed_fields(before: dict, after: dict, fields: tuple[str, ...]) -> list[str]:
    """The names of the `fields` whose stored values differ."""
    return [f for f in fields if (before.get(f) or "") != (after.get(f) or "")]


def _changed_keys(before: dict, after: dict) -> list[str]:
    """The keys whose answers differ. A missing answer and a blank one are the same."""
    def answer(data: dict, key: str) -> object:
        value = data.get(key)
        return None if value in ("", [], {}) or value is False else value

    return sorted(k for k in {*before, *after} if answer(before, k) != answer(after, k))


def field_names(fields: list[str]) -> str:
    """Field names as the logs show them, without their values."""
    return ", ".join(dict.fromkeys("contractor" if f == "contractor_id" else f.replace("_", " ") for f in fields))


def _custom_changes(before: dict, after: dict) -> list[str]:
    return _changed_keys(before["custom_data"], after["custom_data"])


def _planning_changes(before: dict, after: dict) -> list[str]:
    # Cleaned on both sides, so that keys the form adds with nothing in them do not count.
    return _changed_keys(clean_planning_data(before["planning_data"]), clean_planning_data(after["planning_data"]))


def describe_form_changes(before: dict, after: dict) -> list[str]:
    """Which custom fields and planning entries changed."""
    changes: list[str] = []
    custom = _custom_changes(before, after)
    if custom:
        changes.append(f"Custom Fields Updated ({field_names(custom)})")
    planning = _planning_changes(before, after)
    if planning:
        changes.append(f"Planning Data Updated ({field_names(planning)})")
    return changes


def describe_decision_changes(
    body: PermitPatchIn, cur: dict, saved: dict, changes: list[str], email_changes: list[str]
) -> None:
    """Status, money and assignment changes, for the activity log and the staff email."""
    if body.status is not None and body.status != cur["status"]:
        changes.append(f"Status -> {in_sentence('permit_status', body.status)}")
        email_changes.append(f"Status: {in_sentence('permit_status', body.status)} (was {in_sentence('permit_status', cur['status'])})")
    if saved["payment_status"] != cur["payment_status"]:
        changes.append(f"Payment -> {in_sentence('payment_status', saved['payment_status'])}")
        email_changes.append(f"Payment Status: {in_sentence('payment_status', saved['payment_status'])} (was {in_sentence('payment_status', cur['payment_status'])})")
    if body.fee_amount is not None and saved["fee_amount"] != cur["fee_amount"]:
        changes.append(f"Fee -> {saved['fee_amount'] or '(none)'}")
        email_changes.append(f"Fee Amount: {saved['fee_amount'] or '(none)'}")
    if body.assigned_to is not None and body.assigned_to.strip() != cur["assigned_to"]:
        changes.append(f"Assigned -> {body.assigned_to.strip()}")
        email_changes.append(f"Assigned To: {body.assigned_to.strip() or '(unassigned)'}")


def describe_detail_changes(
    body: PermitPatchIn, cur: dict, saved: dict, changes: list[str], email_changes: list[str]
) -> None:
    """Changes to the application's details."""
    changed = changed_fields(cur, saved, _DETAIL_FIELDS)
    if changed:
        changes.append(f"Application Details Updated ({field_names(changed)})")
        email_changes.append("Updated Fields: " + field_names(changed))
    changes.extend(describe_form_changes(cur, saved))
    if _custom_changes(cur, saved):
        email_changes.append("Custom Application Fields updated")
    if _planning_changes(cur, saved):
        email_changes.append("Planning & Zoning Data updated")
    if saved["expires_at"] != cur["expires_at"]:
        changes.append(f"Expiration Date -> {in_words(saved['expires_at']) or '(cleared)'}")
        email_changes.append(f"Expiration Date: {in_words(saved['expires_at']) or '(cleared)'}")
    if body.assessment_final_date is not None and body.assessment_final_date.strip() != (cur["assessment_final_date"] or ""):
        label = f"Assessment Final Date -> {in_words(body.assessment_final_date.strip()) or '(cleared)'}"
        changes.append(label)
        email_changes.append(label)


def log_permit_activity(
    conn: Conn, permit_id: int, body: PermitPatchIn, user: dict,
    changes: list[str], notes_changed: bool,
) -> None:
    if changes or notes_changed:
        log_activity(
            conn, permit_id, ", ".join(changes) if changes else "Review Updated", user["username"], (body.review_notes or "").strip(),
        )


def audited_changes(changes: list[str], *, status_changed: bool, notes_changed: bool) -> list[str]:
    """What the permit.updated audit entry lists. A status change writes its own entry, so it is left out."""
    edited = [c for c in changes if not (status_changed and c.startswith("Status -> "))]
    if notes_changed:
        edited.append("Review notes updated")
    return edited


def send_permit_update_notices(
    conn: Conn, request: Request | None, body: PermitPatchIn, cur: dict, user: dict, result: dict,
    status_change, next_status: str, applicant_email: str, email_changes: list[str],
) -> None:
    """Tell the applicant and the staff what changed."""
    status_changed = body.status is not None and body.status != cur["status"]
    fee_changed = body.fee_amount is not None and result["fee_amount_cents"] != cur["fee_amount_cents"]
    approved = bool(status_change) and next_status == "approved"
    pay_ctx = build_payment_context(conn, result) if fee_changed or approved else {"payable": False}
    told = ""  # stays empty when nothing here is news to the applicant
    waived = result["fee_summary"]["waivers_cents"] - cur["fee_summary"]["waivers_cents"] if body.payment_status == "waived" else 0
    if waived > 0 and not status_change:
        told = tell_applicant_of_credit(conn, result, "waiver", waived)
    if status_change:
        owed = f"{payment_request_text(result, pay_ctx)}{escrow_notice(result)}".strip() if approved else ""
        waiver = f"The city waived {format_cents(waived)} of the fees." if waived > 0 else ""
        told = notify_permit_status_change(status_change, payment_text=f"{waiver}\n\n{owed}".strip(), conn=conn)
    if fee_changed and not approved and pay_ctx["payable"] and applicant_email:
        told = was_told(applicant_email, send_permit_payment_request(applicant_email, result, pay_ctx, conn=conn))
    if told:
        result["told"] = told
    if email_changes:
        action_summary = f"Status: {in_sentence('permit_status', body.status)}" if status_changed else "Details Updated"
        notify_permit_staff(
            "permits_updated",
            result,
            action_summary,
            "\n".join(email_changes),
            user["username"],
            request=request,
            conn=conn,
        )


def edit_permit(permit_id: int, body: PermitPatchIn, user: dict, *, request: Request | None = None) -> dict:
    """Save what staff changed, and tell the applicant and the staff who follow permits."""
    if body.status is not None and body.status not in PERMIT_STATUSES:
        raise Refusal("Invalid permit status")
    if body.payment_status is not None and body.payment_status not in PAYMENT_STATUSES:
        raise Refusal("Invalid payment status")

    with pool.connection() as conn, conn.transaction():
        locked = conn.execute("SELECT id FROM permits WHERE id = %s FOR UPDATE", (permit_id,)).fetchone()
        if not locked:
            raise NotFound("Permit not found")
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
