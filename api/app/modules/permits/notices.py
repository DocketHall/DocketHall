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

from ...refusals import TooMany
from ...values.money import format_cents
from ... import tenancy
from ...payments.payment_links import build_external_payment_url
from ...db import pool
from ...messages.mail import send_direct_email, send_notification_email
from ...payments.stripe_api import get_external_payment_url, key_rejected, load_stripe_row
from .catalog.reading import load_settings
from ...messages import mail
from ...limits import rate_limit
from ...auth.staff import staff_who_may
from ...db.rows import Conn
from .links import own_permit_link, staff_permit_link


logger = logging.getLogger(__name__)


def applicant_notice_allowed(email: str) -> bool:
    """Limit the notices an applicant's own actions can send to one address."""

    if not rate_limit.is_rate_limiting_enabled():
        return True
    tenant = tenancy.get_current_tenant_slug()
    allowed, _, _ = rate_limit.rate_limiter.check("permit_applicant_email", f"{tenant}:{email.strip().lower()}", 10, 3600)
    return allowed


def refuse_repeat(key: str, what: str) -> None:
    """Refuse a second batch of the same messages within five minutes. Ask your question first, or the answer is refused."""
    if not rate_limit.is_rate_limiting_enabled():
        return
    tenant = tenancy.get_current_tenant_slug()
    allowed, _, _ = rate_limit.rate_limiter.check(key, tenant, 1, 300)
    if not allowed:
        raise TooMany(f"{what} recently sent. Please wait a few minutes before retrying.")


def notify_permit_staff(
    event_key: str,
    permit: dict,
    action_label: str,
    details: str,
    actor: str,
    *,
    request: Request | None = None,
    conn: Conn | None = None,
    told: tuple[str, ...] = (),
) -> None:
    """Queue a staff group notification and per-permit watcher emails with a direct link to the permit.

    ``told`` is the addresses of those who get another message about the same event.

    With ``conn`` they are saved in the caller's transaction. Without it, this is best effort.
    """
    if conn is None:
        try:
            with pool.connection() as own, own.transaction():
                notify_permit_staff(event_key, permit, action_label, details, actor, request=request, conn=own, told=told)
        except Exception:
            logger.warning("Failed notifying staff about permit %s", permit.get("id"), exc_info=True)
        return
    pnum = permit.get("permit_number") or f"#{permit.get('id')}"
    addr = permit.get("property_address") or ""
    header = f"Permit {pnum} ({addr})" if addr else f"Permit {pnum}"
    body_lines = [f"{header} was updated by {actor}.", f"Update: {action_label}"]
    if details:
        body_lines.append(details)
    subject = f"Permit {pnum} — {action_label}"
    body_text = "\n".join(body_lines)
    link = f"/app{staff_permit_link(permit['id'])}"
    send_notification_email(
        event_key,
        subject,
        body_text,
        link_path=link,
        conn=conn,
        actor=actor,
        not_to=told,
    )

    others = (*mail.resolve_event_recipients(conn, event_key), mail.own_address(conn, actor), *told)
    not_again = {address.lower() for address in others}
    watching = {r["user_id"] for r in conn.execute("SELECT user_id FROM permit_watchers WHERE permit_id = %s", (permit["id"],))}
    watcher_emails = [
        u["email"] for u in staff_who_may(conn, "permits.manage")
        if u["id"] in watching and u["email"] and u["email"].lower() not in not_again
    ]
    if watcher_emails:
        send_direct_email(
            watcher_emails,
            subject,
            body_text,
            link_path=link,
            conn=conn,
        )


def build_payment_context(conn: Conn, permit: dict) -> dict:
    """The payment link and instructions for a permit that owes a known fee."""
    cents = permit["fee_summary"]["balance_due_cents"]
    if cents <= 0:
        return {"payable": False, "pay_url": "", "stripe_enabled": False, "instructions": ""}
    settings = load_settings(conn)
    payer = {
        "name": permit.get("applicant_name"),
        "email": permit.get("applicant_email"),
        "phone": permit.get("applicant_phone"),
        "address1": permit.get("property_address"),
    }
    pay_url = build_external_payment_url(settings.get("payment_url", ""), permit["permit_number"], cents, payer=payer)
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


def _amount_due(permit: dict) -> str:
    return format_cents(permit["fee_summary"]["balance_due_cents"])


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
    return "\n\n".join([f"Amount due: {_amount_due(permit)}", *_payment_instruction_lines(pay_ctx)])


def received_text(permit: dict, pay_ctx: dict) -> str:
    """What follows "we received your application": its fee and how to pay it, what is still needed and what to do next."""
    text = ""
    if pay_ctx["payable"]:
        text += f"\n\nFee Amount: {_amount_due(permit)}\n"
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
    return f"\n\nA refundable escrow deposit of {format_cents(due)} is also required before the permit can be issued. Contact the city to pay it."


def send_permit_payment_request(
    applicant_email: str,
    permit: dict,
    pay_ctx: dict,
    *,
    conn: Conn | None = None,
) -> bool:
    """Email a payment request to the applicant when a payable fee is set. Answers whether it was emailed."""
    if not applicant_email or not pay_ctx.get("payable"):
        return False
    pnum = permit.get("permit_number") or f"#{permit.get('id')}"
    amt_label = _amount_due(permit)
    about = (
        f"your permit application {pnum} ({permit.get('permit_type_name', '')} — {permit.get('permit_use_name', '')}) "
        f"for {permit.get('property_address', '')}."
    )
    costs = permit["fee_summary"]["escrow_shortfall_due_cents"]
    lines = [
        f"{amt_label} is due for {about}" if costs else f"A fee of {amt_label} has been assessed for {about}",
        *([f"This includes {format_cents(costs)} of consultant costs that the escrow deposit does not cover. "
           "The city gives out the certificate, closes the permit and releases escrow once they are paid."] if costs else []),
        *_payment_instruction_lines(pay_ctx),
    ]
    return send_direct_email(
        [applicant_email],
        f"Payment Request for Permit {pnum}: {amt_label}",
        "\n\n".join(lines),
        link_path=f"/app{own_permit_link(permit['id'])}",
        conn=conn,
    ) > 0
