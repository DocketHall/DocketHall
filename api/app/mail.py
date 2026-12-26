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
from urllib.parse import urlparse

from .env import settings as env_settings
from . import mail_server, outbox, tenancy
from .auth.roles import effective_permissions, has_permission
from .db import pool
from .registry import module_of_event, staff_permission_for_unchosen
from .rows import Conn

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


def _staff_with(conn: Conn, permission: str) -> list[str]:
    """The addresses of the active staff who have this permission."""
    rows = conn.execute(
        "SELECT email, role, permissions FROM users WHERE is_active = TRUE AND email <> '' "
        "AND role NOT IN ('applicant', 'read_only') ORDER BY id"
    ).fetchall()
    return [
        r["email"].strip() for r in rows
        if has_permission({"permissions": effective_permissions(r["role"], r["permissions"])}, permission)
    ]


def resolve_event_recipients(conn: Conn, event_key: str) -> list[str]:
    routing = load_notification_routing(conn)
    saved = routing.get(event_key)
    ev = saved if isinstance(saved, dict) else {}
    if ev.get("email_enabled") is False:
        return []

    recipients: list[str] = []
    seen: set[str] = set()

    user_ids = [int(uid) for uid in (ev.get("user_ids") or []) if isinstance(uid, int) or str(uid).isdigit()]
    if user_ids:
        u_rows = conn.execute(
            "SELECT email FROM users WHERE id = ANY(%s) AND is_active = TRUE AND email <> '' "
            "AND role NOT IN ('applicant', 'read_only')",
            (user_ids,),
        ).fetchall()
        for (em,) in u_rows:
            clean = (em or "").strip()
            if clean and clean.lower() not in seen:
                seen.add(clean.lower())
                recipients.append(clean)

    for raw_em in (ev.get("extra_emails") or "").split(","):
        clean = raw_em.strip()
        if clean and clean.lower() not in seen:
            seen.add(clean.lower())
            recipients.append(clean)

    permission = staff_permission_for_unchosen(event_key)
    if permission and not user_ids and not (ev.get("extra_emails") or "").strip():
        return _staff_with(conn, permission)
    return recipients


def is_set_up(conn: Conn) -> bool:
    """Whether outgoing email is on and complete. While it is not, nothing is queued."""
    return mail_server.get_smtp_config(conn) is not None


def _is_allowed_host(netloc: str) -> bool:
    """Validate host header against ALLOWED_HOSTS env var (fail-closed when unset)."""
    raw = env_settings.allowed_hosts.strip()
    if not raw:
        return False
    clean_netloc = (netloc or "").strip()
    if not clean_netloc or "@" in clean_netloc or "/" in clean_netloc or "\\" in clean_netloc:
        return False
    host = clean_netloc.split(":", 1)[0].strip().lower()
    if not host:
        return False
    for pat in (p.strip().lower() for p in raw.split(",") if p.strip()):
        if pat.startswith("*."):
            if host == pat[2:] or host.endswith(pat[1:]):
                return True
        elif host == pat:
            return True
    return False


def _local_base_url(request: Request) -> str:
    """The address of this computer as the request names it, or "" for any other host."""
    raw_host = (request.headers.get("host") or "").strip()
    if "@" in raw_host or "/" in raw_host or "\\" in raw_host:
        return ""
    host = raw_host.split(":", 1)[0].strip().lower()
    allowed_local: tuple[str, ...] = ("localhost", "127.0.0.1")
    if env_settings.civicdesk_test_pg.strip() == "1":
        allowed_local = ("localhost", "127.0.0.1", "testserver")
    return f"http://{raw_host}" if host in allowed_local else ""


def _allowed_request_base_url(request: Request) -> str:
    """The first allowed address among the request's Origin, Referer and Host headers, or ""."""
    origin = (request.headers.get("origin") or "").strip().rstrip("/")
    if origin.startswith(("http://", "https://")):
        po = urlparse(origin)
        if _is_allowed_host(po.netloc):
            return origin
    referer = (request.headers.get("referer") or "").strip()
    if referer.startswith(("http://", "https://")):
        p = urlparse(referer)
        if p.scheme and p.netloc and _is_allowed_host(p.netloc):
            return f"{p.scheme}://{p.netloc}"
    raw_proto = (request.headers.get("x-forwarded-proto") or request.url.scheme or "http").split(",")[0].strip().lower()
    proto = raw_proto if raw_proto in ("http", "https") else "http"
    host = (request.headers.get("x-forwarded-host") or request.headers.get("host") or "").split(",")[0].strip()
    if host and _is_allowed_host(host):
        return f"{proto}://{host}"
    return ""


def get_app_base_url(request: Request | None = None, *, require_configured: bool = True) -> str:
    """Resolve the public base URL for links in notification emails."""

    if tenancy.is_multi_tenant():
        tenant_url = tenancy.resolve_tenant_base_url()
        if tenant_url:
            return tenant_url
        if (tenancy.get_current_tenant_slug() or "default").lower() != "default":
            return ""
    env_url = env_settings.app_base_url.strip().rstrip("/")
    if env_url:
        return env_url
    if require_configured:
        # Only trust localhost when APP_BASE_URL is unset so Origin/Host cannot poison reset/SSO links.
        # Allow FastAPI TestClient's synthetic "testserver" host strictly under CIVICDESK_TEST_PG=1.
        return _local_base_url(request) if request is not None else ""
    from_request = _allowed_request_base_url(request) if request is not None else ""
    return from_request or "http://localhost:8080"


def _with_link(body: str, link_path: str, request: Request | None) -> str:
    base = get_app_base_url(request, require_configured=True) if link_path else ""
    if not base:
        return body
    path = link_path if link_path.startswith("/") else f"/{link_path}"
    # Only the workspace under /app asks who you are; every other page a message links to is public.
    needs_sign_in = path == "/app" or path.startswith(("/app/", "/app#", "/app?"))
    note = " (sign-in required)" if needs_sign_in else ""
    return f"{body}\n\nOpen it online{note}: {base}{path}"


def _queue_email(conn: Conn, recipients, subject: str, body: str, *, label: str, expires_in: timedelta | None = None) -> int:
    """Save one message on ``conn`` if outgoing email is set up and there is someone to send it to."""
    if not recipients or not mail_server.get_smtp_config(conn):
        return 0
    outbox.enqueue(
        conn,
        "email",
        {"to": recipients, "subject": subject, "body": body},
        label=label,
        recipient=", ".join(recipients),
        subject=subject,
        module_id=module_of_event(label),
        expires_in=expires_in,
    )
    return len(recipients)


def send_notification_email(
    event_key: str,
    subject: str,
    body: str,
    *,
    link_path: str = "",
    request: Request | None = None,
    conn: Conn | None = None,
    not_to: str = "",
) -> int:
    """Queue an email notification routed per-module/event to selected users & emails.

    With ``conn`` the message is saved in the caller's transaction and any error is raised.
    Without it, this is best effort. Returns how many recipients it was queued for
    (0 when email is off or nobody is selected). ``not_to`` is an address left out, for the person
    whose own action this reports.
    """
    body = _with_link(body, link_path, request)

    def queue(on: Conn) -> int:
        to = [e for e in resolve_event_recipients(on, event_key) if e.lower() != not_to.strip().lower()]
        return _queue_email(on, to, subject, body, label=event_key)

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
    request: Request | None = None,
    conn: Conn | None = None,
    expires_in: timedelta | None = None,
) -> int:
    """Queue an email to explicit recipient addresses (e.g. permit applicant).

    ``conn`` works as in ``send_notification_email``. ``expires_in`` is how long the message is
    still worth sending, for one that holds a link that expires. Returns how many recipients it
    was queued for.
    """
    cleaned = [e.strip() for e in to_emails if e and "@" in e]
    if not cleaned:
        return 0
    body = _with_link(body, link_path, request)
    if conn is not None:
        return _queue_email(conn, cleaned, subject, body, label="direct_email", expires_in=expires_in)
    try:
        with pool.connection() as own:
            return _queue_email(own, cleaned, subject, body, label="direct_email", expires_in=expires_in)
    except Exception:
        logger.warning("Could not queue a direct email", exc_info=True)
        return 0
