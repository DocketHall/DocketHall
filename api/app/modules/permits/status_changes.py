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

"""Changing a permit's status, its expiry and automatic issue on payment."""
from datetime import date, timedelta
import logging
from fastapi import HTTPException

from ...saving.ask_first import ask_first
from ...audit import record_audit
from ...values.civic_time import city_today
from ...values.dates import shown_date
from ...values.field_errors import field_error
from ...messages.mail import send_direct_email
from ...values.money import format_cents
from ...registry import is_feature_enabled
from ...messages.told import was_told, who_is_told
from .activity import log_activity
from .contractors import check_contractor_compliance
from .fees import permit_payment_received
from .holder_rules import why_not_withdraw
from .loading import get_permit_or_404
from .notices import applicant_notice_allowed, build_payment_context, payment_request_text
from .visit_rules import visits_cancelled
from .whose_permit import resolve_applicant_email
from .renewal_bills import renewals_charged_on
from .revocation import follow_permit_status
from .schema import CITY_ACTION_PERMIT_STATUSES, PERMIT_STATUSES
from .status_emails import status_news
from .holds import ask_to_go_past, holding_back
from .workflow import approve_default_step, clear_answered_request, end_open_steps, maybe_trigger_as_built_pending, resume_steps_after_revisions
from ...messages import webhooks
from ...db.rows import Conn
from .links import own_permit_link
from ...text.words import in_sentence

logger = logging.getLogger(__name__)

def _expiration_for_rule(conn: Conn, permit_type_id: int | None) -> date | None:
    """Default expiration date for a newly issued permit of this type, or None."""
    if not permit_type_id:
        return None
    row = conn.execute("SELECT expiration_rule FROM permit_types WHERE id = %s", (permit_type_id,)).fetchone()
    rule = row["expiration_rule"] if row else "none"
    if rule == "calendar_year":
        return date(city_today(conn).year, 12, 31)
    if rule == "one_year":
        return city_today(conn) + timedelta(days=365)
    return None


# status: (what staff do, what the applicant is emailed). Revoking has its own page, with a reason.
ENDED_BY_STAFF = {"denied": ("Deny", "the denial and its reason"), "withdrawn": ("Withdraw", "that it was withdrawn")}


def _refuse_change_of_revoked(status: str) -> None:
    if status == "revoked":
        raise HTTPException(
            status_code=409,
            detail="This permit is revoked. Its status changes only when it is reinstated, with a reason.",
        )


def _refuse_withdrawing_denied(status: str, new_status: str) -> None:
    if status == "denied" and new_status == "withdrawn":
        raise HTTPException(
            status_code=409, detail="This application was denied, so there is nothing left to withdraw. The denial and its reason stay on record.",
        )


def _ask_before_ending(conn: Conn, permit: dict, new_status: str) -> None:
    """Denying and withdrawing end an application. The status can be set back, but the email and the visits cannot."""
    if new_status not in ENDED_BY_STAFF:
        return
    verb, what = ENDED_BY_STAFF[new_status]
    ask_first(
        "permits.end", f"{verb} permit {permit['permit_number']}?",
        because=[
            who_is_told(conn, [resolve_applicant_email(conn, permit)], what),
            visits_cancelled(permit),
            "Changing the status back later does not take back the email or restore an inspection.",
        ],
        button=f"{verb} Permit", danger=True,
    )


def move_permit(
    conn: Conn,
    permit: dict,
    new_status: str,
    actor: str,
    *,
    log: tuple[str, str] | None = None,
    why: str = "",
    notes: str = "",
    step: str = "",
    set_expiration: bool = True,
) -> dict:
    """Write a new status, with everything that follows from it and both logs. Every change of status ends here.

    `permit` is as it was before. `log` is the entry in the permit's activity log, when it is not the usual one, and
    `why` ends the one in the audit log. Pass what this returns to `notify_permit_status_change`, which tells the
    applicant (with `notes`, and the review `step` that asked) and the webhooks.
    """
    permit_id, previous = permit["id"], permit["status"]
    # A reinstated permit goes on as it was.
    newly_issued = new_status == "issued" and previous != "revoked"
    expires = _expiration_for_rule(conn, permit["permit_type_id"]) if newly_issued and set_expiration else None
    conn.execute(
        "UPDATE permits SET status = %s, "
        "issued_at = CASE WHEN %s THEN COALESCE(issued_at, now()) ELSE issued_at END, "
        "closed_at = CASE WHEN %s THEN COALESCE(closed_at, now()) ELSE closed_at END, "
        "expires_at = COALESCE(expires_at, %s::date), updated_at = now() WHERE id = %s",
        (new_status, new_status == "issued", new_status == "closed", expires, permit_id),
    )
    action, note = log or (f"Status -> {in_sentence('permit_status', new_status)}", notes)
    if action:
        log_activity(conn, permit_id, action, actor, note)
    if newly_issued:
        maybe_trigger_as_built_pending(conn, permit_id)
        end_open_steps(conn, permit_id)
    if new_status == "approved":
        approve_default_step(conn, permit)
    follow_permit_status(conn, permit_id, new_status, actor=actor)
    record_audit(
        actor, "permit.status_changed", "permits", permit["permit_number"],
        f"{permit['permit_number']}: {in_sentence('permit_status', previous)} -> {in_sentence('permit_status', new_status)}{why}", conn=conn,
    )
    return _describe_status_change(conn, permit, new_status, notes=notes, step=step)


def apply_permit_status_change(
    conn: Conn,
    permit_id: int,
    new_status: str,
    user: dict,
    *,
    review_notes: str | None = None,
    set_expiration: bool = True,
    in_history: bool = True,
) -> dict:
    """Change a permit's status to another one, as staff chose it.

    Staff are asked first when something holds the permit back (`holds.py`).
    Run inside a transaction. Raises HTTPException when the change is not allowed.
    Nothing is emailed here: pass the returned dict to `notify_permit_status_change`.
    """
    if new_status not in PERMIT_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid permit status")
    if not conn.execute("SELECT id FROM permits WHERE id = %s FOR UPDATE", (permit_id,)).fetchone():
        raise HTTPException(status_code=404, detail="Permit not found")
    permit = get_permit_or_404(conn, permit_id)
    _refuse_change_of_revoked(permit["status"])
    _refuse_withdrawing_denied(permit["status"], new_status)
    notes = (review_notes or "").strip()
    if new_status == "denied" and not (notes or permit["review_notes"]):
        raise field_error("Enter the reason for the denial in Review Notes, which the applicant reads.", "review_notes")
    ask_to_go_past(conn, permit, new_status, user["username"])
    _ask_before_ending(conn, permit, new_status)
    conn.execute(
        "UPDATE permits SET review_notes = COALESCE(%s, review_notes), reviewed_by = %s WHERE id = %s",
        (notes if review_notes is not None else None, user["username"], permit_id),
    )
    return move_permit(
        conn, permit, new_status, user["username"],
        log=None if in_history else ("", ""), notes=notes, set_expiration=set_expiration,
    )


def review_started(conn: Conn, permit: dict, username: str) -> dict | None:
    """Somebody began to review the permit, whichever button they used. One that still waited for that is now under review."""
    return move_permit(conn, permit, "under_review", username) if permit["status"] == "submitted" else None


def reopen_on_applicant_resubmission(conn: Conn, permit: dict, username: str) -> None:
    """The applicant sent back what the city asked them to change. Review goes on where it stopped."""
    change = move_permit(
        conn, permit, "under_review", username,
        log=("Applicant Resubmitted", f"{in_sentence('permit_status', 'needs_info')} -> {in_sentence('permit_status', 'under_review')}"), why=" (applicant sent it back)",
    )
    resume_steps_after_revisions(conn, permit["id"])
    clear_answered_request(conn, permit["id"], username)
    notify_permit_status_change(change, conn=conn)


def _ask_before_withdrawing(conn: Conn, permit: dict) -> None:
    bill, owed = permit["fee_on_bill"], permit["fee_summary"]["balance_due_cents"]
    paid = permit_payment_received(conn, permit["id"]) or bool(bill and bill["payment_status"] in ("paid", "partial"))
    ask_first(
        "permits.withdraw", f"Withdraw application {permit['permit_number']}?",
        because=[
            "The city stops its review, and no permit is issued.",
            visits_cancelled(permit),
            f"The unpaid {format_cents(owed)} is no longer asked for." if owed > 0 else "",
            f"Bill {bill['reference_number']} stays open. Contact City Hall about it." if bill and bill["owed_cents"] else "",
            "This does not refund what is already paid. The city decides about refunds: contact City Hall." if paid else "",
            "You cannot undo this. To go ahead later, you would send in a new application.",
        ],
        button="Withdraw Application", danger=True,
    )


def withdraw_by_applicant(conn: Conn, permit: dict, username: str) -> str:
    """The applicant takes the application back. Answers in words whether they were emailed."""
    if refusal := why_not_withdraw(permit["status"], permit["purchased"]):
        raise HTTPException(status_code=409, detail=refusal)
    _ask_before_withdrawing(conn, permit)
    change = move_permit(
        conn, permit, "withdrawn", username,
        log=("Applicant Withdrew", f"{in_sentence('permit_status', permit['status'])} -> {in_sentence('permit_status', 'withdrawn')}"),
        why=" (by the applicant)",
    )
    return notify_permit_status_change(change, conn=conn)


def _issued_lines(conn: Conn, permit_id: int) -> list[str]:
    """What the holder of a new permit needs: what was paid, where the papers are and what comes next."""
    permit = get_permit_or_404(conn, permit_id)
    lines = []
    paid = int((permit.get("fee_summary") or {}).get("payments_cents") or 0)
    if paid > 0:
        lines.append(f"Paid: {format_cents(paid)}. Download your receipt from the permit's page.")
    still_owed = payment_request_text(permit, build_payment_context(conn, permit))
    if still_owed:
        lines.append(f"Part of the fee is still unpaid.\n\n{still_owed}" if paid > 0 else f"The fee is still unpaid.\n\n{still_owed}")
    bill = permit["fee_on_bill"]
    if bill and bill["owed_cents"]:
        lines.append(f"{bill['text']} Pay it under My Account, or contact City Hall.")
    until = f" It is valid until {shown_date(permit['expires_at'])}." if permit.get("expires_at") else ""
    lines.append(f"Open the permit's page to print your permit.{until}")
    if is_feature_enabled("permits", "inspections"):
        lines.append("Next: do the work, and schedule its inspections on the Inspections tab of the permit's page.")
    return lines


def _standing_note(permit: dict, new_status: str) -> str:
    """The review notes already on the permit, when the applicant should read them with this change.

    What was asked for under Needs Info is answered once the city approves, so it is not repeated then.
    """
    answered = new_status == "approved" and permit["status"] == "needs_info"
    return permit["review_notes"] if new_status in ("needs_info", "denied", "approved") and not answered else ""


def _describe_status_change(conn: Conn, permit: dict, new_status: str, *, notes: str, step: str) -> dict:
    """What `notify_permit_status_change` needs. `permit` is as it was before the change."""
    return {
        "id": permit["id"],
        "permit_number": permit["permit_number"],
        "property_address": permit["property_address"],
        "previous_status": permit["status"],
        "status": new_status,
        "step": step,
        "applicant_email": resolve_applicant_email(conn, permit),
        "issued_lines": _issued_lines(conn, permit["id"]) if new_status == "issued" else [],
        # Applicants see the review notes on the permit; the email carries them when they need to act on them.
        "applicant_note": notes or _standing_note(permit, new_status),
    }


def tell_webhooks_of_status(change: dict, *, conn: Conn) -> None:
    """For a caller whose own message tells the holder what became of the permit."""
    webhooks.dispatch_webhook_event(
        "permit.status_changed",
        {"id": change["id"], "permit_number": change["permit_number"], "status": change["status"]},
        conn=conn,
    )


def notify_permit_status_change(change: dict, *, payment_text: str = "", conn: Conn) -> str:
    """Tell the webhooks and the applicant about a change that `move_permit` made. Answers in words whether the applicant was emailed."""
    tell_webhooks_of_status(change, conn=conn)
    if not change["applicant_email"]:  # harmless: the mailer sends nothing without an address, and the answer is the same
        return was_told("", None)
    headline, happened, next_step = status_news(
        change["status"], change["previous_status"], f"{change['permit_number']} ({change['property_address']})", change["step"]
    )
    paragraphs = [happened]
    if change["applicant_note"]:
        heading = "Reason for the revocation" if change["status"] == "revoked" else "Notes from the city"
        paragraphs.append(f"{heading}:\n{change['applicant_note']}")
    if payment_text:
        paragraphs.append(payment_text)
    if next_step:
        paragraphs.append(next_step)
    if change["status"] == "issued":
        paragraphs.extend(change["issued_lines"])
    sent = send_direct_email(
        [change["applicant_email"]],
        f"Permit {change['permit_number']}: {headline}",
        "\n\n".join(paragraphs),
        link_path=f"/app{own_permit_link(change['id'])}",
        conn=conn,
    )
    return was_told(change["applicant_email"], sent)


def _auto_issue_blocker(conn: Conn, permit: dict) -> str:
    """Why a paid permit still needs a person before it is issued, or ""."""
    if held := holding_back(conn, permit, "issued"):
        return " ".join(held)
    # Staff may issue to a contractor the city does not know. Without a person to look, the permit waits.
    if (
        permit["contractor_id"] is None and (permit["contractor_name"] or permit["contractor_license"])
        and not check_contractor_compliance(conn, permit["contractor_license"])["matched"]
    ):
        return "The contractor is not in the city's contractor registry."
    return ""


def _tell_applicant_about_missing_documents(conn: Conn, permit: dict) -> None:
    """Say why a permit that is normally issued on payment was not."""
    email = resolve_applicant_email(conn, permit)
    if not email or not applicant_notice_allowed(email):
        return
    number = permit["permit_number"]
    send_direct_email(
        [email],
        f"Permit {number}: documents needed before it is issued",
        f"We received your payment for permit {number}, but the permit has not been issued yet.\n\n"
        f"Still needed: {', '.join(permit['missing_documents'])}.\n\n"
        "Add these on the permit's Documents tab. City staff will then review them and issue the permit.",
        link_path=f"/app{own_permit_link(permit['id'])}",
        conn=conn,
    )


def _announce_auto_issue(conn: Conn, change: dict) -> None:
    """Send what a staff status change sends, without letting a failure undo the payment.

    The messages are saved with the payment, so they leave only once it is committed, and are dropped with it
    when it is rolled back (an online payment reported twice, for one).
    """
    try:
        with conn.transaction():  # a savepoint
            notify_permit_status_change(change, conn=conn)
    except Exception:
        logger.warning("Could not send the notices that permit %s was issued", change["id"], exc_info=True)


def _is_paid(permit: dict) -> bool:
    """Whether the city has the whole fee, on the permit and on the bill that stands for it."""
    bill = permit["fee_on_bill"]
    if bill and bill["owed_cents"]:
        return False
    on_bill = bool(bill) and bill["payment_status"] == "paid" and not permit["fee_summary"]["balance_due_cents"]
    return permit["payment_status"] == "paid" or on_bill


def go_on_when_bill_is_paid(conn: Conn, reference: str, actor: str) -> None:
    """Issue the renewal whose fee was on this bill, when its type is issued on payment."""
    for permit_id in renewals_charged_on(conn, reference):
        maybe_auto_issue_permit(conn, permit_id, actor)


def maybe_auto_issue_permit(conn: Conn, permit_id: int, actor_username: str) -> bool:
    row = conn.execute(
        "SELECT p.status, pt.pricing_mode, pt.auto_issue_on_payment "
        "FROM permits p LEFT JOIN permit_types pt ON pt.id = p.permit_type_id "
        "WHERE p.id = %s FOR UPDATE OF p",
        (permit_id,),
    ).fetchone()
    if not row:
        return False
    cur_status = row["status"]
    pricing_mode = row["pricing_mode"]
    auto_issue = row["auto_issue_on_payment"]
    if (
        pricing_mode == "fixed_instant"
        and bool(auto_issue)
        and cur_status in CITY_ACTION_PERMIT_STATUSES
        and _is_paid(permit := get_permit_or_404(conn, permit_id))
    ):
        blocker = _auto_issue_blocker(conn, permit)
        if blocker:
            held_before = conn.execute(
                "SELECT 1 FROM permit_activity_log WHERE permit_id = %s AND action = 'Auto-Issue Held' LIMIT 1", (permit_id,)
            ).fetchone()
            if permit["missing_documents"] and not held_before:
                _tell_applicant_about_missing_documents(conn, permit)
            log_activity(
                conn, permit_id, "Auto-Issue Held", actor_username, f"Payment received, but staff must issue this permit: {blocker}",
            )
            return False
        # The actor is whoever recorded the payment: a staff member, or "stripe" for one made online.
        change = move_permit(
            conn, permit, "issued", actor_username, why=" (automatically, on payment)",
            log=("Auto-Issued on Payment", "Fixed-fee permit automatically issued upon payment confirmation."),
        )
        _announce_auto_issue(conn, change)
        return True
    return False
