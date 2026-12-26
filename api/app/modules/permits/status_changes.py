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

"""Changing a permit's status: the gates, expiry and automatic issue."""
from datetime import date, timedelta
import logging
from fastapi import HTTPException
from typing import Any

from ...audit import record_audit
from ...civic_time import city_today
from ...dates import shown_date
from ...field_errors import field_error
from ...mail import send_direct_email
from ...money import format_cents
from ...registry import is_feature_enabled
from .contractors import check_contractor_compliance
from .loading import get_permit_or_404
from .notices import applicant_notice_allowed, build_payment_context, payment_request_text, resolve_applicant_email
from .revocation import follow_permit_status
from .schema import PERMIT_STATUSES
from .status_emails import status_news
from .workflow import maybe_trigger_as_built_pending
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


def _balance_overrides(permit: dict, override_unpaid_balance: bool) -> list[tuple[str, str]]:
    """Raise when money is owed on `permit`; otherwise what was overridden to close it."""
    summary = permit.get("fee_summary") or {}
    # A denied permit's unpaid fees are due again once it is closed instead.
    bal_cents = int(summary.get("balance_due_cents") or 0) + int(summary.get("not_collected_cents") or 0)
    if bal_cents <= 0:
        return []
    if not override_unpaid_balance:
        raise HTTPException(
            status_code=400,
            detail=f"Balance due of ${bal_cents / 100:,.2f} remains unpaid. Record payment or check the override option to close.",
        )
    return [("permits.balance_override", f"a balance of ${bal_cents / 100:,.2f} was unpaid")]


def _unfinished_inspection_overrides(permit: dict, override_inspections: bool) -> list[tuple[str, str]]:
    """Raise when an inspection failed or is still to come, or there was no final one; otherwise what was overridden."""
    issues = " ".join(permit["closing_inspection_issues"])
    if not issues:
        return []
    if not override_inspections:
        raise HTTPException(
            status_code=400,
            detail=f"{issues} Finish the inspections, or check the inspections override to close the permit anyway.",
        )
    return [("permits.inspections_override", f"its inspections were unfinished: {issues.rstrip('.')}")]


def _closing_overrides(permit: dict, override_unpaid_balance: bool, override_inspections: bool) -> list[tuple[str, str]]:
    """Raise when `permit` may not be closed; otherwise what was overridden to close it."""
    if permit.get("requires_as_built") and permit.get("as_built_status") != "approved":
        raise HTTPException(status_code=400, detail="Waiting on approved As-Built drawing.")
    owed = _balance_overrides(permit, override_unpaid_balance)
    return owed + _unfinished_inspection_overrides(permit, override_inspections)


def _prerequisite_and_escrow_overrides(permit: dict, override_gates: bool) -> list[tuple[str, str]]:
    """Raise when a prerequisite or escrow deposit holds issuance; otherwise what was overridden."""
    unmet: list[str] = []
    if permit.get("unmet_prerequisites"):
        prereq_list = ", ".join(p["permit_number"] for p in permit["unmet_prerequisites"])
        if not override_gates:
            raise HTTPException(
                status_code=400,
                detail=f"Prerequisite permit(s) must be approved before issuance: {prereq_list}",
            )
        unmet.append(f"prerequisite permit(s) not approved: {prereq_list}")
    escrow_due = int((permit.get("fee_summary") or {}).get("escrow_due_cents") or 0)
    if escrow_due > 0:
        if not override_gates:
            raise HTTPException(
                status_code=400,
                detail=f"An escrow deposit of ${escrow_due / 100:,.2f} is required before issuance. Record it under Fees & Escrow.",
            )
        unmet.append(f"escrow deposit of ${escrow_due / 100:,.2f} not received")
    return [("permits.gates_override", "; ".join(unmet))] if unmet else []


def _compliance_overrides(conn: Conn, permit: dict, override_compliance: bool) -> list[tuple[str, str]]:
    """Raise when the contractor fails the compliance check; otherwise what was overridden."""
    cid = permit.get("contractor_id")
    lic = permit.get("contractor_license") or ""
    if cid is None and not lic:
        return []
    comp = check_contractor_compliance(conn, lic, contractor_id=cid)
    if not comp["matched"] or comp["compliant"]:
        return []
    if not override_compliance:
        raise HTTPException(
            status_code=400,
            detail="Contractor Compliance Gate failed before issuance: " + "; ".join(comp["issues"]),
        )
    return [("permits.compliance_override", f"the contractor failed the compliance check: {'; '.join(comp['issues'])}")]


def _document_overrides(permit: dict, override_gates: bool) -> list[tuple[str, str]]:
    """Raise when required documents are missing; otherwise what was overridden."""
    missing = ", ".join(permit["missing_documents"])
    if not missing:
        return []
    if not override_gates:
        raise HTTPException(
            status_code=400,
            detail=f"Required documents are missing: {missing}. Add them, or override the check and give a reason.",
        )
    return [("permits.gates_override", f"required documents were missing: {missing}")]


def _enforce_status_gates(
    conn: Conn,
    permit: dict,
    new_status: str,
    *,
    override_compliance: bool = False,
    override_gates: bool = False,
    override_unpaid_balance: bool = False,
    override_inspections: bool = False,
) -> list[tuple[str, str]]:
    """Raise HTTP 400 when `permit` may not move to `new_status`.

    Returns what the override flags let through, as (audit action, what was wrong) pairs.
    """
    if new_status == "closed":
        return _closing_overrides(permit, override_unpaid_balance, override_inspections)
    if new_status not in ("approved", "issued"):
        return []
    documents = _document_overrides(permit, override_gates)
    if new_status == "approved":
        return documents
    gates = _prerequisite_and_escrow_overrides(permit, override_gates)
    return documents + gates + _compliance_overrides(conn, permit, override_compliance)


def _unpaid_too(permit: dict, new_status: str, overridden: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """What was unpaid when a permit was issued past a check, for the log. An unpaid fee alone does not hold a permit."""
    if new_status != "issued" or not overridden:
        return []
    cents = permit["fee_summary"]["balance_due_cents"]
    return [("permits.gates_override", f"a balance of ${cents / 100:,.2f} was unpaid")] if cents > 0 else []


def _reason_for_override(new_status: str, overridden: list[tuple[str, str]], override_reason: str | None) -> str:
    """Why staff approved or issued past what held the permit. "" when nothing held it, or when it is being closed."""
    if new_status not in ("approved", "issued") or not overridden:
        return ""
    reason = (override_reason or "").strip()
    if not reason:
        raise field_error("Enter a reason for overriding the issuance checks.", "override_reason")
    return reason


def _record_overrides(
    conn: Conn, permit: dict, new_status: str, overridden: list[tuple[str, str]], reason: str, username: str
) -> None:
    """The audit log says what was overridden. The permit's activity log, which only staff see, says why."""
    done = new_status.title()
    because = f". Reason: {reason}" if reason else ""
    for action, what in overridden:
        record_audit(
            username,
            action,
            "permits",
            str(permit["id"]),
            f"{done} {permit['permit_number']} although {what}{because}",
            conn=conn,
        )
    if reason:
        conn.execute(
            "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) VALUES (%s, %s, %s, %s)",
            (permit["id"], f"{done} With Override", username, f"{reason} (Overrode: {'; '.join(what for _, what in overridden)})"),
        )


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
    override_compliance: bool = False,
    override_gates: bool = False,
    override_unpaid_balance: bool = False,
    override_inspections: bool = False,
    override_reason: str | None = None,
    set_expiration: bool = True,
    log_activity: bool = True,
) -> dict:
    """Change a permit's status under the same rules everywhere.

    Approving or issuing past anything that holds the permit needs `override_reason`.
    Run inside a transaction. Raises HTTPException (400 or 404) when the change is not allowed.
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
    overridden: list[tuple[str, str]] = []
    if changed:
        overridden = _enforce_status_gates(
            conn,
            permit,
            new_status,
            override_compliance=override_compliance,
            override_gates=override_gates,
            override_unpaid_balance=override_unpaid_balance,
            override_inspections=override_inspections,
        )
    if new_status == "denied" and not (notes or permit["review_notes"]):
        raise field_error("Enter the reason for the denial in Review Notes, which the applicant reads.", "review_notes")
    reason = _reason_for_override(new_status, overridden, override_reason)
    overridden = overridden + _unpaid_too(permit, new_status, overridden)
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
        if log_activity:
            conn.execute(
                "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) VALUES (%s, %s, %s, %s)",
                (permit_id, f"Status -> {new_status}" if changed else "Review Updated", user["username"], notes or ""),
            )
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
    _record_overrides(conn, permit, new_status, overridden, reason, user["username"])
    return _describe_status_change(
        conn,
        permit,
        new_status,
        notes=notes,
        balance_overridden=any(action == "permits.balance_override" for action, _ in overridden),
    )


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


def _describe_status_change(
    conn: Conn, permit: dict, new_status: str, *, notes: str | None = None, balance_overridden: bool = False
) -> dict:
    """What `notify_permit_status_change` needs. `permit` is as it was before the change."""
    return {
        "id": permit["id"],
        "permit_number": permit["permit_number"],
        "property_address": permit["property_address"],
        "previous_status": permit["status"],
        "status": new_status,
        "changed": permit["status"] != new_status,
        "balance_overridden": balance_overridden,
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


def _auto_issue_blocker(conn: Conn, permit: dict, type_template: Any) -> str:
    """Why a paid permit still needs a person before it is issued, or ""."""
    if permit["missing_documents"]:
        return f"Missing documents: {', '.join(permit['missing_documents'])}"
    try:
        _enforce_status_gates(conn, permit, "issued")
    except HTTPException as exc:
        return str(exc.detail)
    # Every permit gets a default step; only steps the city set up or assigned to someone hold it back.
    has_own_steps = isinstance(type_template, list) and bool(type_template)
    waiting = [
        s["step_name"]
        for s in permit["workflow_steps"]
        if s["status"] in ("pending", "in_progress", "revisions_required") and (has_own_steps or s["assigned_to"])
    ]
    if waiting:
        return f"Review not finished: {', '.join(waiting)}"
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
        "SELECT p.status, p.payment_status, p.permit_type_id, pt.pricing_mode, pt.auto_issue_on_payment, pt.workflow_template "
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
    type_template = row["workflow_template"]
    if (
        pricing_mode == "fixed_instant"
        and bool(auto_issue)
        and pay_status == "paid"
        and cur_status in ("submitted", "under_review", "in_review", "approved")
    ):
        permit = get_permit_or_404(conn, permit_id)
        blocker = _auto_issue_blocker(conn, permit, type_template)
        if blocker:
            held_before = conn.execute(
                "SELECT 1 FROM permit_activity_log WHERE permit_id = %s AND action = 'Auto-Issue Held' LIMIT 1", (permit_id,)
            ).fetchone()
            if permit["missing_documents"] and not held_before:
                _tell_applicant_about_missing_documents(conn, permit)
            conn.execute(
                "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
                "VALUES (%s, 'Auto-Issue Held', %s, %s)",
                (permit_id, actor_username, f"Payment received, but staff must issue this permit: {blocker}"),
            )
            return False
        conn.execute(
            "UPDATE permits SET status = 'issued', issued_at = COALESCE(issued_at, now()), "
            "expires_at = COALESCE(expires_at, %s), updated_at = now() WHERE id = %s",
            (_expiration_for_rule(conn, type_id), permit_id),
        )
        conn.execute(
            "UPDATE permit_workflow_steps SET status = 'na', completed_at = now() "
            "WHERE permit_id = %s AND status IN ('pending', 'in_progress')",
            (permit_id,),
        )
        conn.execute(
            "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
            "VALUES (%s, 'Auto-Issued on Payment', %s, 'Fixed-fee permit automatically issued upon payment confirmation.')",
            (permit_id, actor_username),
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
