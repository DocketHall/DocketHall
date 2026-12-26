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

"""Messages to applicants and staff, and payment requests."""
import logging
from fastapi import Request

from ... import tenancy
from ...payment_links import build_external_payment_url
from ...auth.roles import effective_permissions, has_permission
from ...db import pool
from ...mail import send_direct_email, send_notification_email
from ...stripe_api import get_external_payment_url, key_rejected, load_stripe_row
from .fees import has_payable_fee
from .loading import load_settings
from ... import mail
from ... import rate_limit
from ...rows import Conn


logger = logging.getLogger(__name__)


def resolve_applicant_email(conn: Conn, permit: dict) -> str:
    """Address for notices to the applicant, or "" when there is none that may be used.

    An address typed by an applicant is unproven, so notices go to the verified address of the
    applicant's account. An address entered by staff is used as entered.
    """
    typed = (permit.get("applicant_email") or "").strip()
    row = conn.execute(
        "SELECT p.applicant_email_set_by, p.applicant_user_id, p.applicant_username, "
        "u.email, COALESCE(u.email_verified, FALSE) AS email_verified, u.role, u.permissions "
        "FROM permits p LEFT JOIN users u ON u.id = p.applicant_user_id WHERE p.id = %s",
        (permit["id"],),
    ).fetchone()
    if not row:
        return ""
    set_by = row["applicant_email_set_by"]
    user_id = row["applicant_user_id"]
    username = row["applicant_username"]
    account_email = row["email"]
    verified = row["email_verified"]
    role = row["role"]
    grants = row["permissions"]
    is_staff = bool(role) and has_permission(
        {"permissions": effective_permissions(role, grants if isinstance(grants, list) else None)}, "permits.manage"
    )
    # Imported records have no applicant account at all.
    entered_by_staff = bool(set_by) or is_staff or (user_id is None and not username)
    account = (account_email or "").strip() if verified or is_staff else ""
    email = (typed if entered_by_staff else "") or account
    return email if "@" in email else ""


def applicant_notice_allowed(email: str) -> bool:
    """Limit the notices an applicant's own actions can send to one address."""

    if not rate_limit.is_rate_limiting_enabled():
        return True
    tenant = (tenancy.get_current_tenant_slug() or "default").lower().strip()
    allowed, _, _ = rate_limit.rate_limiter.check("permit_applicant_email", f"{tenant}:{email.strip().lower()}", 10, 3600)
    return allowed


def own_address(conn: Conn, username: str) -> str:
    row = conn.execute("SELECT email FROM users WHERE username = %s", (username,)).fetchone()
    return (row["email"] or "").strip() if row else ""


def notify_permit_staff(
    event_key: str,
    permit: dict,
    action_label: str,
    details: str,
    actor: str,
    *,
    request: Request | None = None,
    conn: Conn | None = None,
) -> None:
    """Queue a staff group notification and per-permit watcher emails with a direct link to the permit.

    With ``conn`` they are saved in the caller's transaction. Without it, this is best effort.
    """
    if conn is None:
        try:
            with pool.connection() as own, own.transaction():
                notify_permit_staff(event_key, permit, action_label, details, actor, request=request, conn=own)
        except Exception:
            logger.warning("Failed notifying staff about permit %s", permit.get("id"), exc_info=True)
        return
    pnum = permit.get("permit_number") or f"#{permit.get('id')}"
    addr = permit.get("property_address") or ""
    header = f"Permit {pnum} ({addr})" if addr else f"Permit {pnum}"
    body_lines = [f"{header} was updated by {actor}.", f"Update: {action_label}"]
    if details:
        body_lines.append(details)
    subject = f"[DocketHall] Permit {pnum} — {action_label}"
    body_text = "\n".join(body_lines)
    link = f"/app#permits-review/{permit['id']}"
    # Nobody needs an email about what they have just done themselves.
    actor_email = own_address(conn, actor)
    send_notification_email(
        event_key,
        subject,
        body_text,
        link_path=link,
        request=request,
        conn=conn,
        not_to=actor_email,
    )

    group_emails = {e.lower() for e in mail.resolve_event_recipients(conn, event_key)} | {actor_email.lower()}
    w_rows = conn.execute(
        "SELECT u.email FROM permit_watchers pw "
        "JOIN users u ON u.id = pw.user_id "
        "WHERE pw.permit_id = %s AND u.is_active = TRUE AND u.email <> '' "
        "AND u.role NOT IN ('applicant', 'read_only')",
        (permit["id"],),
    ).fetchall()
    watcher_emails = [r["email"].strip() for r in w_rows if r["email"] and r["email"].strip().lower() not in group_emails]
    if watcher_emails:
        send_direct_email(
            watcher_emails,
            subject,
            body_text,
            link_path=link,
            request=request,
            conn=conn,
        )


def build_payment_context(conn: Conn, permit: dict) -> dict:
    """Gather payment link/instructions for an unpaid permit with a known fee."""
    if not has_payable_fee(permit):
        return {"payable": False, "pay_url": "", "stripe_enabled": False, "instructions": ""}
    settings = load_settings(conn)
    pay_url = build_external_payment_url(settings.get("payment_url", ""), permit)
    stripe_enabled = card_payments_on(conn)
    return {
        "payable": True,
        "pay_url": pay_url,
        "stripe_enabled": stripe_enabled,
        "instructions": emailed_instructions(conn, settings, card_payments=stripe_enabled),
    }


def card_payments_on(conn: Conn) -> bool:
    """Whether an email may tell someone to pay by card."""
    return bool(load_stripe_row(conn).get("enabled")) and not key_rejected(conn)


def emailed_instructions(conn: Conn, settings: dict, *, card_payments: bool) -> str:
    """The city's payment instructions, when they fit the way the email says to pay.

    With card payment on, an external payment page is not used, and the instructions written beside its address
    are about that page. So they are left out.
    """
    if card_payments and get_external_payment_url(conn):
        return ""
    return (settings.get("payment_instructions") or "").strip()


def _payment_amount_text(permit: dict) -> str:
    summary = permit.get("fee_summary") or {}
    if summary.get("payments_cents") or summary.get("waivers_cents"):
        return f"${int(summary.get('balance_due_cents') or 0) / 100:,.2f}"
    return (permit.get("fee_amount") or "").strip()


def _payment_instruction_lines(pay_ctx: dict) -> list[str]:
    lines = []
    if pay_ctx.get("stripe_enabled"):
        lines.append("Please sign in to pay online by card.")
    elif pay_ctx.get("pay_url"):
        lines.append(f"Pay online: {pay_ctx['pay_url']}")
    if pay_ctx.get("instructions"):
        lines.append(f"Payment Instructions: {pay_ctx['instructions']}")
    if not lines:
        lines.append("Contact City Hall to pay.")
    return lines


def payment_request_text(permit: dict, pay_ctx: dict) -> str:
    """A payment request to include in another applicant email, or "" when nothing is payable."""
    if not pay_ctx.get("payable"):
        return ""
    return "\n\n".join([f"Amount due: {_payment_amount_text(permit)}", *_payment_instruction_lines(pay_ctx)])


def received_text(permit: dict, pay_ctx: dict) -> str:
    """What follows "we received your application": its fee and how to pay it, what is still needed and what to do next."""
    text = ""
    if pay_ctx["payable"]:
        text += f"\n\nFee Amount: {permit['fee_amount']}\n"
        if pay_ctx["stripe_enabled"]:
            text += "Pay by card on the permit's page."
        elif pay_ctx["pay_url"]:
            text += f"Pay online: {pay_ctx['pay_url']}"
        else:
            text += "Contact City Hall to pay."
    text += escrow_notice(permit)
    if permit.get("missing_documents"):
        text += (
            f"\n\nStill needed: {', '.join(permit['missing_documents'])}. Your application cannot be fully reviewed without them. "
            "Add them on the permit's Documents tab."
        )
    return f"{text}\n\nWe will email you when the status of your application changes."


def escrow_notice(permit: dict) -> str:
    """A paragraph for applicant emails about an escrow deposit still owed, or ""."""
    due = int((permit.get("fee_summary") or {}).get("escrow_due_cents") or 0)
    if due <= 0:
        return ""
    return f"\n\nA refundable escrow deposit of ${due / 100:,.2f} is also required before the permit can be issued. Contact the city to pay it."


def send_permit_payment_request(
    applicant_email: str,
    permit: dict,
    pay_ctx: dict,
    *,
    request: Request | None = None,
    balance_due_text: str = "",
    conn: Conn | None = None,
) -> None:
    """Email a payment request to the applicant when a payable fee is set."""
    if not applicant_email or not pay_ctx.get("payable"):
        return
    pnum = permit.get("permit_number") or f"#{permit.get('id')}"
    amt_label = balance_due_text or _payment_amount_text(permit)
    lines = [
        f"A fee of {amt_label} has been assessed for your permit application {pnum} "
        f"({permit.get('permit_type_name', '')} — {permit.get('permit_use_name', '')}) "
        f"for {permit.get('property_address', '')}.",
        *_payment_instruction_lines(pay_ctx),
    ]
    send_direct_email(
        [applicant_email],
        f"[DocketHall] Payment Request for Permit {pnum}: {amt_label}",
        "\n\n".join(lines),
        link_path=f"/app#my-permits/{permit['id']}",
        request=request,
        conn=conn,
    )
