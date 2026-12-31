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

"""Queueing email: recipients, links and the send helpers features call."""
import logging
from datetime import timedelta
from fastapi import Request

from ..text.stand_ins import person
from ..env import settings as env_settings
from .. import tenancy
from . import mail_server, outbox
from ..auth.staff import staff_who_may
from ..db import pool
from ..registry import module_of_event, permissions_for_alerts, staff_permission_for_unchosen
from ..db.rows import Conn

logger = logging.getLogger(__name__)


def load_notification_routing(conn: Conn) -> dict:
    row = conn.execute(
        "SELECT config FROM core_integrations WHERE provider = 'email_routing'"
    ).fetchone()
    return dict(row[0]) if (row and isinstance(row[0], dict)) else {}


def should_show_gavel_event(routing: dict, event_key: str, user_id: int, has_default_perm: bool) -> bool:
    if not has_default_perm:
        return False
    rule = routing.get(event_key)
    if not isinstance(rule, dict):
        return True
    if rule.get("gavel_enabled") is False:
        return False
    user_ids = [int(uid) for uid in (rule.get("user_ids") or []) if isinstance(uid, int) or str(uid).isdigit()]
    if user_ids:
        return user_id in user_ids
    return True


def resolve_event_recipients(conn: Conn, event_key: str) -> list[str]:
    routing = load_notification_routing(conn)
    saved = routing.get(event_key)
    ev = saved if isinstance(saved, dict) else {}
    if ev.get("email_enabled") is False:
        return []

    user_ids = {int(uid) for uid in (ev.get("user_ids") or []) if isinstance(uid, int) or str(uid).isdigit()}
    # Somebody chosen earlier may have lost their access since.
    may_be_told = staff_who_may(conn, *permissions_for_alerts(event_key.split("_")[0])) if user_ids else []
    recipients = list({u["email"].lower(): u["email"] for u in may_be_told if u["id"] in user_ids and u["email"]}.values())
    seen = {email.lower() for email in recipients}

    for raw_em in (ev.get("extra_emails") or "").split(","):
        clean = raw_em.strip()
        if clean and clean.lower() not in seen:
            seen.add(clean.lower())
            recipients.append(clean)

    permission = staff_permission_for_unchosen(event_key)
    if permission and not user_ids and not (ev.get("extra_emails") or "").strip():
        return [u["email"] for u in staff_who_may(conn, permission) if u["email"]]
    return recipients


def is_set_up(conn: Conn) -> bool:
    """Whether outgoing email is on and complete. While it is not, nothing is queued."""
    return mail_server.get_smtp_config(conn) is not None


def _local_base_url(request: Request) -> str:
    """The address of this computer as the request names it, or "" for any other host."""
    raw_host = (request.headers.get("host") or "").strip()
    if "@" in raw_host or "/" in raw_host or "\\" in raw_host:
        return ""
    host = raw_host.split(":", 1)[0].strip().lower()
    allowed_local: tuple[str, ...] = ("localhost", "127.0.0.1")
    if env_settings.dockethall_test_pg.strip() == "1":
        allowed_local = ("localhost", "127.0.0.1", "testserver")
    return f"http://{raw_host}" if host in allowed_local else ""


def email_base_url() -> str:
    """The address that links in messages and papers start with, or "" while the server has none.

    It never comes from a request: whoever opens the link is not on the computer that asked for it.
    """
    if tenancy.is_multi_tenant():
        tenant_url = tenancy.resolve_tenant_base_url()
        if tenant_url or tenancy.get_current_tenant_slug() != "default":
            return tenant_url
    return env_settings.app_base_url.strip().rstrip("/")


def get_app_base_url(request: Request) -> str:
    """The address to send this visitor's own browser back to, such as after paying or signing in elsewhere.

    Without a configured address only this computer's own name is believed, so a made-up Host cannot
    choose where someone lands. For a message, use ``email_base_url``.
    """
    return email_base_url() or _local_base_url(request)


_DEFAULT_ACTION_LABELS: tuple[tuple[str, str], ...] = (
    ("/app#my-permits/", "Open Permit"),
    ("/app/my-permits/", "Open Permit"),
    ("/app#permits-review/", "Review Permit"),
    ("/app/permits-review/", "Review Permit"),
    ("/app#permits-reports", "View Permit Reports"),
    ("/app#contractors", "Review Contractor"),
    ("/app/my-account/contractor", "Manage Contractor Account"),
    ("/app/my-account", "Open My Account"),
    ("/app#my-complaints/", "Open Complaint"),
    ("/app/my-complaints/", "Open Complaint"),
    ("/app#complaints-manage/work_orders", "View Work Orders"),
    ("/app#complaints-manage/", "Review Complaint"),
    ("/app#complaints-manage", "View Complaints"),
    ("/#complaints/", "View Complaint"),
    ("/#complaints", "View Complaints"),
    ("/app#agendas/queue", "Review Agenda Queue"),
    ("/app#agendas/", "Open Agenda"),
    ("/app#council", "View Council Submission"),
    ("/app#citations-manage", "Review Citation"),
    ("/app#forms-manage", "View Form Submissions"),
    ("/#forms", "View Forms"),
    ("/app#notices-manage/", "Open Notice"),
    ("/#notices/", "View Notice"),
    ("/app#blog-manage", "Review Blog Comment"),
    ("/app#calendar-manage/programs", "Manage Programs"),
    ("/app#calendar-manage", "Review Reservations"),
    ("/app#spots", "Manage Spots"),
    ("/app#records-repo/foia", "Review Records Request"),
    ("/#records/", "View Records Request"),
    ("/#records", "View Public Records"),
    ("/app#sla-rules", "View Overdue Items"),
    ("/app/pdf-accessibility/requests", "View Accessibility Requests"),
    ("/pay", "View & Pay Online"),
    ("/#pay", "View & Pay Online"),
    ("/reserve/", "View Reservation"),
    ("/directory", "Open Directory"),
)


def _default_action_label(path: str) -> str:
    """Best-effort CTA button label for a DocketHall link path."""
    lower = path.lower()
    for prefix, label in _DEFAULT_ACTION_LABELS:
        if lower.startswith(prefix):
            return label
    return "Open in DocketHall"


def _resolve_link_action(
    body: str,
    link_path: str,
    *,
    action_label: str = "",
    action_url: str = "",
) -> tuple[str, str, str]:
    """Append the plain-text link and derive a default HTML CTA button when possible."""
    resolved_label = action_label.strip()
    resolved_url = action_url.strip()
    if not link_path:
        return body, resolved_label, resolved_url
    base = email_base_url()
    if not base:
        logger.error("An email was queued without its link, because APP_BASE_URL is not set")
        return body, resolved_label, resolved_url
    path = link_path if link_path.startswith("/") else f"/{link_path}"
    full_url = f"{base}{path}"
    # Only the workspace under /app asks who you are; every other page a message links to is public.
    needs_sign_in = path == "/app" or path.startswith(("/app/", "/app#", "/app?"))
    note = " (sign-in required)" if needs_sign_in else ""
    body_with_link = f"{body}\n\nOpen it online{note}: {full_url}"
    if not resolved_url:
        resolved_url = full_url
        if not resolved_label:
            resolved_label = _default_action_label(path)
    elif not resolved_label:
        resolved_label = _default_action_label(path)
    return body_with_link, resolved_label, resolved_url


def _queue_email(
    conn: Conn,
    recipients,
    subject: str,
    body: str,
    *,
    label: str,
    expires_in: timedelta | None = None,
    action_label: str = "",
    action_url: str = "",
) -> int:
    """Save one message on ``conn`` if outgoing email is set up and there is someone to send it to."""
    if not recipients or not mail_server.get_smtp_config(conn):
        return 0
    payload: dict = {"to": recipients, "subject": subject, "body": body}
    if action_label.strip() and action_url.strip():
        payload["action_label"] = action_label.strip()
        payload["action_url"] = action_url.strip()
    outbox.enqueue(
        conn,
        "email",
        payload,
        label=label,
        recipient=", ".join(recipients),
        subject=subject,
        module_id=module_of_event(label),
        expires_in=expires_in,
    )
    return len(recipients)


def own_address(conn: Conn, username: str) -> str:
    """The address of an account, or "" for a name that is none."""
    row = conn.execute("SELECT email FROM users WHERE username = %s", (person(username),)).fetchone()
    return (row["email"] or "").strip() if row else ""


def send_notification_email(
    event_key: str,
    subject: str,
    body: str,
    *,
    actor: str,
    link_path: str = "",
    conn: Conn | None = None,
    not_to: tuple[str, ...] = (),
    action_label: str = "",
    action_url: str = "",
) -> int:
    """Queue an email notification routed per-module/event to selected users & emails.

    With ``conn`` the message is saved in the caller's transaction and any error is raised.
    Without it, this is best effort. Returns how many recipients it was queued for
    (0 when email is off or nobody is selected). Nobody needs an email about what they have
    just done, so ``actor`` is left out: the username of whoever did it, or "" when nobody signed in did.
    ``not_to`` is the addresses of those who get another message about the same event.
    """
    body, action_label, action_url = _resolve_link_action(
        body, link_path, action_label=action_label, action_url=action_url
    )

    def queue(on: Conn) -> int:
        left_out = {address.strip().lower() for address in (own_address(on, actor), *not_to)}
        to = [e for e in resolve_event_recipients(on, event_key) if e.lower() not in left_out]
        return _queue_email(
            on, to, subject, body, label=event_key, action_label=action_label, action_url=action_url
        )

    if conn is not None:
        return queue(conn)
    try:
        with pool.connection() as own:
            return queue(own)
    except Exception:
        logger.warning("Could not queue notification email for event %s", event_key, exc_info=True)
        return 0


def send_direct_email(
    to_emails: list[str],
    subject: str,
    body: str,
    *,
    link_path: str = "",
    conn: Conn | None = None,
    expires_in: timedelta | None = None,
    action_label: str = "",
    action_url: str = "",
) -> int:
    """Queue an email to explicit recipient addresses (e.g. permit applicant).

    ``conn`` works as in ``send_notification_email``. ``expires_in`` is how long the message is
    still worth sending, for one that holds a link that expires. ``action_label`` and ``action_url``
    add a shared styled button in the HTML email without requiring a separate email method.
    Returns how many recipients it was queued for.
    """
    cleaned = [e.strip() for e in to_emails if e and "@" in e]
    if not cleaned:
        return 0
    body, action_label, action_url = _resolve_link_action(
        body, link_path, action_label=action_label, action_url=action_url
    )
    if conn is not None:
        return _queue_email(
            conn, cleaned, subject, body, label="direct_email", expires_in=expires_in,
            action_label=action_label, action_url=action_url,
        )
    try:
        with pool.connection() as own:
            return _queue_email(
                own, cleaned, subject, body, label="direct_email", expires_in=expires_in,
                action_label=action_label, action_url=action_url,
            )
    except Exception:
        logger.warning("Could not queue a direct email", exc_info=True)
        return 0
