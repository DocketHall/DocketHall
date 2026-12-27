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

from ...audit import record_audit
from ...civic_time import city_today
from ...dates import shown_date
from ...field_errors import field_error
from ...mail import send_direct_email
from ...money import format_cents
from ...registry import is_feature_enabled
from .activity import log_activity
from .contractors import check_contractor_compliance
from .loading import get_permit_or_404
from .notices import applicant_notice_allowed, build_payment_context, payment_request_text
from .whose_permit import resolve_applicant_email
from .revocation import follow_permit_status
from .schema import PERMIT_STATUSES
from .status_emails import status_news
from .holds import ask_to_go_past, holding_back
from .workflow import end_open_steps, maybe_trigger_as_built_pending
from ... import webhooks
from ...rows import Conn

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
    """Change a permit's status under the same rules everywhere.

    Staff are asked first when something holds the permit back (`holds.py`).
    Run inside a transaction. Raises HTTPException when the change is not allowed.
    Nothing is emailed here: pass the returned dict to `notify_permit_status_change` after commit.
    """
    if new_status not in PERMIT_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid permit status")
    if not conn.execute("SELECT id FROM permits WHERE id = %s FOR UPDATE", (permit_id,)).fetchone():
        raise HTTPException(status_code=404, detail="Permit not found")
    permit = get_permit_or_404(conn, permit_id)
    previous = permit["status"]
    _refuse_change_of_revoked(previous)
    _refuse_withdrawing_denied(previous, new_status)
    changed = previous != new_status
    notes = review_notes.strip() if review_notes is not None else None
    if new_status == "denied" and not (notes or permit["review_notes"]):
        raise field_error("Enter the reason for the denial in Review Notes, which the applicant reads.", "review_notes")
    if changed:
        ask_to_go_past(conn, permit, new_status, user["username"])
    new_exp = None
    if changed and new_status == "issued" and set_expiration and not permit.get("expires_at"):
        new_exp = _expiration_for_rule(conn, permit.get("permit_type_id"))
    if changed or notes is not None:
        conn.execute(
            "UPDATE permits SET status = %s, "
            "issued_at = CASE WHEN %s THEN COALESCE(issued_at, now()) ELSE issued_at END, "
            "closed_at = CASE WHEN %s THEN COALESCE(closed_at, now()) ELSE closed_at END, "
            "expires_at = COALESCE(%s::date, expires_at), "
            "review_notes = COALESCE(%s, review_notes), "
            "reviewed_by = %s, updated_at = now() WHERE id = %s",
            (
                new_status,
                changed and new_status == "issued",
                changed and new_status == "closed",
                new_exp,
                notes,
                user["username"],
                permit_id,
            ),
        )
        if in_history:
            log_activity(conn, permit_id, f"Status -> {new_status}" if changed else "Review Updated", user["username"], notes or "")
    if new_status == "issued":
        maybe_trigger_as_built_pending(conn, permit_id)
    if changed:
        follow_permit_status(conn, permit_id, new_status, actor=user["username"])
        record_audit(
            user["username"],
            "permit.status_changed",
            "permits",
            permit["permit_number"],
            f"{permit['permit_number']}: {previous} -> {new_status}",
            conn=conn,
        )
    return _describe_status_change(conn, permit, new_status, notes=notes)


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


def _describe_status_change(conn: Conn, permit: dict, new_status: str, *, notes: str | None = None) -> dict:
    """What `notify_permit_status_change` needs. `permit` is as it was before the change."""
    return {
        "id": permit["id"],
        "permit_number": permit["permit_number"],
        "property_address": permit["property_address"],
        "previous_status": permit["status"],
        "status": new_status,
        "changed": permit["status"] != new_status,
        "applicant_email": resolve_applicant_email(conn, permit),
        "issued_lines": _issued_lines(conn, permit["id"]) if new_status == "issued" else [],
        # Applicants see the review notes on the permit; the email carries them when they need to act on them.
        "applicant_note": notes or _standing_note(permit, new_status),
    }


def notify_permit_status_change(change: dict, *, payment_text: str = "", conn: Conn | None = None) -> None:
    """Send the webhook and applicant email for a committed `apply_permit_status_change` result."""
    if not change.get("changed"):
        return

    webhooks.dispatch_webhook_event(
        "permit.status_changed",
        {"id": change["id"], "permit_number": change["permit_number"], "status": change["status"]},
        conn=conn,
    )
    if change.get("applicant_email"):
        headline, happened, next_step = status_news(
            change["status"], change.get("previous_status") or "", f"{change['permit_number']} ({change['property_address']})"
        )
        paragraphs = [happened]
        if change.get("applicant_note"):
            heading = "Reason for the revocation" if change["status"] == "revoked" else "Notes from the city"
            paragraphs.append(f"{heading}:\n{change['applicant_note']}")
        if payment_text:
            paragraphs.append(payment_text)
        if next_step:
            paragraphs.append(next_step)
        if change["status"] == "issued":
            paragraphs.extend(change.get("issued_lines") or [])
        send_direct_email(
            [change["applicant_email"]],
            f"[DocketHall] Permit {change['permit_number']}: {headline}",
            "\n\n".join(paragraphs),
            link_path=f"/app#my-permits/{change['id']}",
            conn=conn,
        )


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
        f"[DocketHall] Permit {number}: documents needed before it is issued",
        f"We received your payment for permit {number}, but the permit has not been issued yet.\n\n"
        f"Still needed: {', '.join(permit['missing_documents'])}.\n\n"
        "Add these on the permit's Documents tab. City staff will then review them and issue the permit.",
        link_path=f"/app#my-permits/{permit['id']}",
        conn=conn,
    )


def _announce_auto_issue(conn: Conn, permit: dict) -> None:
    """Send what a staff status change sends, without letting a failure undo the payment.

    The messages are saved with the payment, so they leave only once it is committed, and are dropped with it
    when it is rolled back (an online payment reported twice, for one).
    """
    try:
        with conn.transaction():  # a savepoint
            notify_permit_status_change(_describe_status_change(conn, permit, "issued"), conn=conn)
    except Exception:
        logger.warning("Could not send the notices that permit %s was issued", permit["id"], exc_info=True)


def maybe_auto_issue_permit(conn: Conn, permit_id: int, actor_username: str) -> bool:
    row = conn.execute(
        "SELECT p.status, p.payment_status, p.permit_type_id, pt.pricing_mode, pt.auto_issue_on_payment "
        "FROM permits p LEFT JOIN permit_types pt ON pt.id = p.permit_type_id "
        "WHERE p.id = %s",
        (permit_id,),
    ).fetchone()
    if not row:
        return False
    cur_status = row["status"]
    pay_status = row["payment_status"]
    type_id = row["permit_type_id"]
    pricing_mode = row["pricing_mode"]
    auto_issue = row["auto_issue_on_payment"]
    if (
        pricing_mode == "fixed_instant"
        and bool(auto_issue)
        and pay_status == "paid"
        and cur_status in ("submitted", "under_review", "in_review", "approved")
    ):
        permit = get_permit_or_404(conn, permit_id)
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
        conn.execute(
            "UPDATE permits SET status = 'issued', issued_at = COALESCE(issued_at, now()), "
            "expires_at = COALESCE(expires_at, %s), updated_at = now() WHERE id = %s",
            (_expiration_for_rule(conn, type_id), permit_id),
        )
        end_open_steps(conn, permit_id)
        log_activity(
            conn, permit_id, "Auto-Issued on Payment", actor_username, "Fixed-fee permit automatically issued upon payment confirmation.",
        )
        # The actor is whoever recorded the payment: a staff member, or "stripe" for one made online.
        record_audit(
            actor_username,
            "permit.status_changed",
            "permits",
            permit["permit_number"],
            f"{permit['permit_number']}: {cur_status} -> issued (automatically, on payment)",
            conn=conn,
        )
        maybe_trigger_as_built_pending(conn, permit_id)
        _announce_auto_issue(conn, permit)
        return True
    return False
