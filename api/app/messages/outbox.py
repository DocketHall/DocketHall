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

"""Email, text message and webhook messages waiting to be sent.

A message is a row in ``core_outbox``, written in the same transaction as the change that caused it.
A background thread sends it afterwards, so it survives a restart and a mail server that is down.

Delivery is at least once: a process that dies between sending and deleting the row sends it again.
A sent message is deleted at once. The body is encrypted (it may hold one-time links) and is cleared
when it expires. SMTP settings and webhook addresses and secrets are read when sending, not stored here.
The table is left out of backups: restoring one would send old messages again.
"""
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
import contextvars
from datetime import timedelta
import json
import logging
import threading
import urllib.request

from fastapi import APIRouter, Depends, HTTPException, Response

from ..answers.paging import Limit, Offset, cut_page
from ..env import settings as env_settings
from ..audit import record_audit
from ..auth.config import is_demo_mode, require_not_demo_mode
from ..auth.sessions import require_admin
from ..credentials.crypto import decrypt_secret, encrypt_secret
from ..db import pool
from ..registry import is_module_enabled
from ..site_settings.queries import load_city_title_or_name, load_site_settings
from .. import tenancy
from . import email_layout, mail_server, webhook_delivery
from ..other_sites import http_client
from ..db.rows import Conn, Row, returned_row
from ..answers import Answer
from typing import Literal

MessageStatus = Literal["pending", "failed"]

MessageKind = Literal["email", "sms", "webhook"]

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/integrations/outbox", tags=["integrations"])

# The wait after each failed attempt. A message is given up on after one more attempt than this.
_BACKOFF = (timedelta(minutes=1), timedelta(minutes=5), timedelta(minutes=30), timedelta(hours=2), timedelta(hours=6))
MAX_ATTEMPTS = len(_BACKOFF) + 1
# How long a dispatcher holds a message before another may take it over. Longer than any one send.
_LEASE = timedelta(minutes=10)
DEFAULT_LIFETIME = timedelta(days=3)
_KEEP_FAILED = timedelta(days=30)

_POLL_SECONDS = 5
_WORKERS = 4
_BATCH_PER_WORKER = 25

TABLES = """
CREATE TABLE core_outbox (
    id              BIGSERIAL PRIMARY KEY,
    kind            TEXT NOT NULL
        CONSTRAINT core_outbox_kind_allowed CHECK (kind IN ('email', 'sms', 'webhook')),
    label           TEXT NOT NULL DEFAULT '',
    module_id       TEXT NOT NULL DEFAULT '',
    recipient       TEXT NOT NULL DEFAULT '',
    subject         TEXT NOT NULL DEFAULT '',
    payload         TEXT NOT NULL DEFAULT '',
    status          TEXT NOT NULL DEFAULT 'pending'
        CONSTRAINT core_outbox_status_allowed CHECK (status IN ('pending', 'failed')),
    attempts        INTEGER NOT NULL DEFAULT 0,
    last_error      TEXT NOT NULL DEFAULT '',
    next_attempt_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at      TIMESTAMPTZ NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX core_outbox_due_idx ON core_outbox (next_attempt_at, id) WHERE status = 'pending';
"""


class OutboxMessageOut(Answer):
    id: int
    kind: MessageKind
    recipient: str
    subject: str
    status: MessageStatus
    attempts: int
    last_error: str
    created_at: str
    next_attempt_at: str | None
    can_retry: bool


class OutboxOut(Answer):
    waiting: int
    failed: int
    messages: list[OutboxMessageOut]


class MessageQueuedOut(Answer):
    queued: bool
    id: int


class _SendFailed(Exception):
    """A reason that is safe to store and show to staff: it never holds a body or a secret."""


class _Drop(Exception):
    """The message must no longer be sent."""


def enqueue(
    conn: Conn,
    kind: str,
    payload: dict,
    *,
    label: str,
    recipient: str,
    subject: str = "",
    module_id: str = "",
    expires_in: timedelta | None = None,
) -> None:
    """Save a message on ``conn``, so it is kept or rolled back with the caller's transaction."""
    if is_demo_mode():
        return
    if kind in ("email", "sms"):
        city = " ".join(load_city_title_or_name(conn).split())
        subject = _tagged(subject, city)
        payload = _signed(payload, city)
    conn.execute(
        "INSERT INTO core_outbox (kind, label, module_id, recipient, subject, payload, expires_at) "
        "VALUES (%s, %s, %s, %s, %s, %s, now() + %s)",
        (kind, label, module_id, recipient[:1000], subject[:300], encrypt_secret(json.dumps(payload, default=str)),
         expires_in or DEFAULT_LIFETIME),
    )
    _wake.set()


def _tagged(text: str, city: str) -> str:
    """A subject or a text message, with who it is from in front. Features leave this out."""
    return f"[{city or 'DocketHall'}] {text}"


def _signed(payload: dict, city: str) -> dict:
    """The message as the city sends it: its name on the subject, and at the end of an email."""
    signed = dict(payload)
    for part in ("subject", "message"):
        if part in signed:
            signed[part] = _tagged(signed[part], city)
    if city and "body" in signed:
        signed["body"] = f"{signed['body']}\n\n{city}"
    return signed


# ------------------------------------------------------------------ sending


def _send_email(msg: dict) -> None:
    with pool.connection() as conn:
        token = msg.get("subscription_token")
        if token and not conn.execute(
            "SELECT 1 FROM public_subscriptions WHERE token = %s AND is_active = TRUE", (token,)
        ).fetchone():
            raise _Drop
        smtp = mail_server.get_smtp_config(conn)
        branding = load_site_settings(conn) if smtp else None
    if not smtp:
        raise _SendFailed("Outgoing email is turned off or incomplete")
    host, port, sender, password, username = smtp
    html_body = msg.get("html_body") or email_layout.render_email_html(
        msg["body"],
        subject=msg["subject"],
        branding=branding,
        base_url=email_layout.resolve_email_base_url(),
        action_label=str(msg.get("action_label") or ""),
        action_url=str(msg.get("action_url") or ""),
    )
    sender_name = " ".join(str((branding or {}).get("city_title") or "").split())
    try:
        mail_server.send_smtp_mail(
            host, port, sender, password, msg["to"], msg["subject"], msg["body"],
            html_body=html_body, sender_name=sender_name, smtp_username=username, extra_headers=msg.get("headers") or {},
        )
    except Exception as exc:
        code = getattr(exc, "smtp_code", None)
        raise _SendFailed(
            f"Mail server refused the message (code {code})" if code
            else f"Could not send the email ({type(exc).__name__})"
        ) from exc


def _send_sms(msg: dict) -> None:
    url = env_settings.sms_webhook_url.strip()
    if not url:
        raise _Drop
    try:
        req = urllib.request.Request(
            url, data=json.dumps(msg).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST"
        )
        with http_client.public_urlopen(http_client.SMS, req):
            pass
    except Exception as exc:
        raise _SendFailed(f"Could not reach the text message service ({type(exc).__name__})") from exc


def _send_webhook(msg: dict) -> None:
    with pool.connection() as conn:
        hook = conn.execute(
            "SELECT target_url, secret FROM outbound_webhooks WHERE id = %s AND enabled = TRUE", (msg["webhook_id"],)
        ).fetchone()
    if not hook:
        raise _Drop
    delivery = webhook_delivery.send_delivery(
        msg["webhook_id"], hook["target_url"], decrypt_secret(hook["secret"]), msg["event"], msg["envelope"]
    )
    if not delivery["success"]:
        raise _SendFailed(delivery["error_message"] or f"HTTP {delivery['status_code']}")


_SENDERS = {"email": _send_email, "sms": _send_sms, "webhook": _send_webhook}


def _tidy(conn: Conn) -> None:
    conn.execute(
        "UPDATE core_outbox SET status = 'failed', payload = '', "
        "last_error = CASE WHEN last_error = '' THEN 'Expired before it could be sent' ELSE last_error END "
        "WHERE id IN (SELECT id FROM core_outbox WHERE payload <> '' AND expires_at <= now() FOR UPDATE SKIP LOCKED)"
    )
    conn.execute("DELETE FROM core_outbox WHERE status = 'failed' AND created_at < now() - %s", (_KEEP_FAILED,))


def _send_next() -> bool:
    """Claim one due message and send it. Returns False when nothing is due."""
    with pool.connection() as conn:
        # The claim is committed before sending, so no transaction stays open while a server is slow.
        row = conn.execute(
            "UPDATE core_outbox SET attempts = attempts + 1, next_attempt_at = now() + %s "
            "WHERE id = (SELECT id FROM core_outbox WHERE status = 'pending' AND next_attempt_at <= now() "
            "AND expires_at > now() ORDER BY next_attempt_at, id LIMIT 1 FOR UPDATE SKIP LOCKED) "
            "RETURNING id, kind, module_id, payload, attempts",
            (_LEASE,),
        ).fetchone()
    if not row:
        return False
    msg_id, kind, module_id = row["id"], row["kind"], row["module_id"]
    payload, attempts = row["payload"], row["attempts"]
    error = ""
    try:
        if module_id and not is_module_enabled(module_id):
            raise _Drop
        plain = decrypt_secret(payload)
        if not plain:
            raise _SendFailed("The saved message cannot be decrypted")
        _SENDERS[kind](json.loads(plain))
    except _Drop:
        pass
    except _SendFailed as exc:
        error = str(exc)
    except Exception as exc:
        logger.warning("Unexpected error while sending a saved message", exc_info=True)
        error = f"Could not send ({type(exc).__name__})"

    with pool.connection() as conn:
        # `attempts` guards against changing a row another dispatcher has since taken over.
        if not error:
            conn.execute("DELETE FROM core_outbox WHERE id = %s AND attempts = %s", (msg_id, attempts))
        else:
            final = attempts >= MAX_ATTEMPTS
            logger.warning("Message #%s (%s) failed, attempt %s: %s", msg_id, kind, attempts, error)
            conn.execute(
                "UPDATE core_outbox SET status = %s, last_error = %s, next_attempt_at = now() + %s "
                "WHERE id = %s AND attempts = %s",
                ("failed" if final else "pending", error[:300],
                 timedelta(0) if final else _BACKOFF[attempts - 1], msg_id, attempts),
            )
    return True


def dispatch_due(limit: int = 100) -> int:
    """Send this city's due messages. Returns how many were taken."""
    with pool.connection() as conn:
        if is_demo_mode():
            conn.execute("DELETE FROM core_outbox")
            return 0
        _tidy(conn)
    done = 0
    while done < limit and not _stop.is_set() and _send_next():
        done += 1
    return done


# ------------------------------------------------------------------ background thread

_wake = threading.Event()
_stop = threading.Event()
_runner: ThreadPoolExecutor | None = None


def _dispatch_all_tenants(workers: ThreadPoolExecutor) -> int:
    total = 0
    for slug, schema in tenancy.all_cities():
        try:
            with tenancy.tenant_context(slug, schema):
                jobs = [
                    workers.submit(contextvars.copy_context().run, dispatch_due, _BATCH_PER_WORKER)
                    for _ in range(_WORKERS)
                ]
                total += sum(job.result() for job in jobs)
        except Exception:
            logger.exception("Sending saved messages failed for tenant %s", slug)
    return total


def _run(may_send: Callable[[], bool]) -> None:
    with ThreadPoolExecutor(max_workers=_WORKERS, thread_name_prefix="outbox") as workers:
        while not _stop.is_set():
            _wake.wait(_POLL_SECONDS)
            _wake.clear()
            try:
                while not _stop.is_set() and may_send() and _dispatch_all_tenants(workers):
                    pass
            except Exception:
                logger.exception("Sending saved messages failed")


def start_dispatcher(may_send: Callable[[], bool] = lambda: True) -> None:
    """Send saved messages in the background, pausing while ``may_send`` answers False."""
    global _runner
    _stop.clear()
    _runner = ThreadPoolExecutor(max_workers=1, thread_name_prefix="outbox-loop")
    _runner.submit(_run, may_send)


def stop_dispatcher() -> None:
    """Wait for the message being sent, then stop. Anything left stays saved."""
    global _runner
    _stop.set()
    _wake.set()
    if _runner:
        _runner.shutdown(wait=True)
        _runner = None
    _stop.clear()


# ------------------------------------------------------------------ staff


def failed_emails(conn: Conn) -> Row | None:
    """How many emails were given up on, and the latest of them. None when there are none."""
    return conn.execute(
        "SELECT id AS latest_id, last_error, created_at, count(*) OVER () AS count FROM core_outbox "
        "WHERE status = 'failed' AND kind = 'email' ORDER BY id DESC LIMIT 1"
    ).fetchone()


@router.get("", response_model=OutboxOut, response_model_exclude_unset=True)
def list_message_problems(
    response: Response, limit: Limit = 100, offset: Offset = 0, _: dict = Depends(require_admin),
):
    """Messages that have failed at least once, without their bodies."""
    with pool.connection() as conn:
        waiting = returned_row(conn.execute("SELECT count(*) FROM core_outbox WHERE status = 'pending'"))[0]
        failed = returned_row(conn.execute("SELECT count(*) FROM core_outbox WHERE status = 'failed'"))[0]
        rows = conn.execute(
            "SELECT id, kind, recipient, subject, status, attempts, last_error, created_at, next_attempt_at, "
            "payload <> '' AND expires_at > now() AS sendable FROM core_outbox "
            "WHERE status = 'failed' OR (status = 'pending' AND last_error <> '') "
            "ORDER BY id DESC LIMIT %s OFFSET %s",
            (limit + 1, offset),
        ).fetchall()
    rows = cut_page(response, rows, limit, offset)
    return {
        "waiting": waiting,
        "failed": failed,
        "messages": [
            {
                "id": r["id"],
                "kind": r["kind"],
                "recipient": r["recipient"],
                "subject": r["subject"],
                "status": r["status"],
                "attempts": r["attempts"],
                "last_error": r["last_error"],
                "created_at": r["created_at"].isoformat(),
                "next_attempt_at": r["next_attempt_at"].isoformat() if r["status"] == "pending" else None,
                "can_retry": bool(r["status"] == "failed" and r["sendable"]),
            }
            for r in rows
        ],
    }


@router.post("/{message_id}/retry", response_model=MessageQueuedOut, response_model_exclude_unset=True)
def retry_message(message_id: int, admin: dict = Depends(require_admin)):
    require_not_demo_mode("Sending messages again")
    with pool.connection() as conn:
        row = conn.execute(
            "UPDATE core_outbox SET status = 'pending', attempts = 0, next_attempt_at = now() "
            "WHERE id = %s AND status = 'failed' AND payload <> '' AND expires_at > now() RETURNING kind",
            (message_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="That message can no longer be sent again")
        record_audit(admin["username"], "integrations.message_retry", "core_outbox", str(message_id), f"Retried {row[0]} message", conn=conn)
    _wake.set()
    return {"queued": True, "id": message_id}
