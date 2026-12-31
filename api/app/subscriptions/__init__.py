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

"""Public citizen email subscriptions and alerts across enabled public modules."""
from datetime import datetime, timedelta, UTC
import hashlib
import logging
import re
import secrets

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import HTMLResponse
from typing import Annotated
from urllib.parse import urlencode
from pydantic import BaseModel, Field

from ..values.web_addresses import web_address
from ..values.bounded_types import Email, Phone, RequiredText
from ..env import settings as env_settings
from ..saving.ask_first import ask_first
from ..audit import record_audit
from ..auth.roles import has_permission
from ..auth.config import is_demo_mode, require_not_demo_mode
from ..auth.sessions import require_admin, require_permission
from ..messages.confirm_pages import email_link_page
from ..limits.rate_limit import check_public_confirm_email_rate_limit
from ..db import pool
from ..values.field_errors import field_error
from ..messages.mail import email_base_url, send_direct_email
from ..messages import outbox
from ..messages.mail_server import get_smtp_config
from ..limits.public_limits import enforce_visitor_limit
from ..registry.module_parts import AlertTopic
from ..registry import get_all_registered_modules, get_enabled_module_ids, is_module_enabled, modules_shown
from ..answers.paging import cut_page
from .models import SubscribeOut, TopicsOut
from ..db.rows import Row, Conn, returned_row
from ..site_settings.contact import city_hall
from ..text.words import counted
from ..answers import OkOut
from ..answers import Answer

router = APIRouter(prefix="/api/subscriptions", tags=["subscriptions"])
logger = logging.getLogger(__name__)


class StaffTopicOut(Answer):
    id: str
    module_id: str
    label: str
    description: str


class SubscriberOut(Answer):
    id: int
    email: str
    topic: str
    topic_label: str
    is_active: bool
    unsubscribed: bool
    created_at: str


class SubscriberDataOut(Answer):
    topics: list[StaffTopicOut]
    counts: dict[str, int]
    subscribers: list[SubscriberOut]
    total: int
    user_count: int


class MailQueuedOut(Answer):
    queued: bool
    recipient_count: int


def _topics() -> dict[str, tuple[str, AlertTopic]]:
    """Every topic by its id, with the module it belongs to."""
    return {topic.id: (m.id, topic) for m in modules_shown() for topic in m.alerts.topics}


def topic_label(topic_id: str) -> str:
    return next((t.label for m in get_all_registered_modules() for t in m.alerts.topics if t.id == topic_id), topic_id)


def _topic_answers(topics: dict[str, tuple[str, AlertTopic]]) -> list[dict]:
    return [
        {"id": t.id, "module_id": module_id, "label": t.label, "description": t.description}
        for module_id, t in topics.values()
    ]


def _require_bulletin_writer(request: Request) -> dict:
    """Someone who may write to the people signed up to at least one topic."""
    return require_permission("*", *(topic.permission for _, topic in _topics().values()))(request)


TABLES = """
CREATE TABLE public_subscriptions (
    id          BIGSERIAL PRIMARY KEY,
    email       TEXT NOT NULL,
    topic       TEXT NOT NULL,
    token       TEXT NOT NULL UNIQUE,
    is_active   BOOLEAN NOT NULL DEFAULT TRUE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    phone           TEXT NOT NULL DEFAULT '',
    sms_enabled     BOOLEAN NOT NULL DEFAULT FALSE,
    unsubscribed_at TIMESTAMPTZ,
    UNIQUE (email, topic)
);
CREATE INDEX public_subs_topic_idx ON public_subscriptions (topic, is_active);

CREATE TABLE subscription_confirm_tokens (
    token_hash      TEXT NOT NULL,
    subscription_id BIGINT NOT NULL REFERENCES public_subscriptions(id) ON DELETE CASCADE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at      TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (token_hash, subscription_id)
);
CREATE INDEX subscription_confirm_tokens_sub_idx ON subscription_confirm_tokens (subscription_id);

CREATE TABLE first_publications (
    topic        TEXT NOT NULL,
    item_id      BIGINT NOT NULL,
    published_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (topic, item_id)
);
"""

_CONFIRM_LINK_HOURS = 48


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.strip().encode("utf-8")).hexdigest()


def _unsubscribe_url(base: str, token: str) -> str:
    return f"{base}/api/subscriptions/unsubscribe?token={token}"


def _one_click_headers(base: str, token: str) -> dict[str, str]:
    """RFC 8058 headers that let a mail program unsubscribe with a single POST."""
    if not base:
        return {}
    return {
        "List-Unsubscribe": f"<{_unsubscribe_url(base, token)}>",
        "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
    }


def _how_to_stop(topic: str, base: str, token: str, office: str) -> str:
    """The last line of every message to a subscriber. `office` is who to ask while there is no address to link to."""
    about = "" if topic == "all" else f" from {topic_label(topic)}"
    if base:
        return f"Unsubscribe{about}: {_unsubscribe_url(base, token)}"
    return f"You signed up for these emails. To stop getting them{about}, contact {office}."


def _queue_subscriber_emails(
    conn: Conn, readers: list[Row], base: str, subject: str, text: str, *, topic: str, module_id: str
) -> None:
    """One message for each subscriber, so a failure is retried for that address alone."""
    office = "" if base else city_hall(conn)
    for reader in readers:
        email, token = reader["email"], reader["token"]
        body = f"{text}\n\n---\n{_how_to_stop(topic, base, token, office)}"
        outbox.enqueue(
            conn,
            "email",
            {"to": [email], "subject": subject, "body": body, "headers": _one_click_headers(base, token),
             "subscription_token": token},
            label=f"subscription:{topic}",
            recipient=email,
            subject=subject,
            module_id=module_id,
        )


def notify_topic_subscribers(
    topic: str,
    subject: str,
    body: str,
    *,
    link_path: str = "",
    conn: Conn | None = None,
) -> None:
    """Queue email (and text) alerts to active public subscribers of a topic.

    With ``conn`` the messages are saved in the caller's transaction and any error is raised.
    Without it, this is best effort.
    """
    topics = _topics()
    if topic not in topics or is_demo_mode():
        return
    module_id = topics[topic][0]
    base = email_base_url()
    path = link_path if (not link_path or link_path.startswith("/")) else f"/{link_path}"
    view_line = f"\n\nView on the Public Portal: {base}{path}" if (base and path) else ""
    if conn is not None:
        _queue_topic(conn, topic, module_id, subject, body, base, view_line)
        return
    try:
        with pool.connection() as own, own.transaction():
            _queue_topic(own, topic, module_id, subject, body, base, view_line)
    except Exception:
        logger.warning("Could not queue subscriber alerts for topic %s", topic, exc_info=True)


def count_recipients(conn: Conn, topic: str) -> int:
    """How many people ``notify_topic_subscribers`` would tell now, by email or text."""
    if is_demo_mode():
        return 0
    by_email, by_text = get_smtp_config(conn) is not None, bool(env_settings.sms_webhook_url.strip())
    return returned_row(conn.execute(
        "SELECT COUNT(*) AS n FROM public_subscriptions WHERE topic = %s AND is_active = TRUE "
        "AND (%s OR (%s AND sms_enabled AND BTRIM(phone) <> ''))",
        (topic, by_email, by_text),
    ))["n"]


def _queue_topic(conn: Conn, topic: str, module_id: str, subject: str, body: str, base: str, view_line: str) -> None:
    smtp = get_smtp_config(conn)
    rows = conn.execute(
        "SELECT email, token, phone, sms_enabled FROM public_subscriptions WHERE topic = %s AND is_active = TRUE",
        (topic,),
    ).fetchall()
    if smtp:
        _queue_subscriber_emails(conn, rows, base, subject, f"{body}{view_line}", topic=topic, module_id=module_id)
    phones = [r["phone"] for r in rows if r["sms_enabled"] and (r["phone"] or "").strip()]
    if phones and env_settings.sms_webhook_url.strip():
        outbox.enqueue(
            conn,
            "sms",
            {"phones": phones, "topic": topic, "subject": subject, "message": f"{subject}: {body[:160]}"},
            label=f"subscription:{topic}",
            recipient=counted(len(phones), 'phone number'),
            subject=subject,
            module_id=module_id,
        )


class SubscribeIn(BaseModel):
    email: Email
    topics: list[Annotated[str, Field(max_length=500)]] = Field(..., max_length=20)
    phone: Phone = ""
    sms_enabled: bool = False


@router.get("/topics", response_model=TopicsOut, response_model_exclude_unset=True)
def list_public_topics():
    enabled = set(get_enabled_module_ids())
    return {"topics": [t for t in _topic_answers(_topics()) if t["module_id"] in enabled]}


def _chosen_topics(topics: list[str]) -> list[str]:
    enabled = set(get_enabled_module_ids())
    allowed = {topic_id for topic_id, (module_id, _) in _topics().items() if module_id in enabled}
    chosen = [t for t in dict.fromkeys(topics) if t in allowed]
    if not chosen:
        raise field_error("Please select at least one notification topic", "topics")
    return chosen


def _save_unconfirmed(email: str, topics: list[str], phone: str) -> tuple[list[tuple[int, str, str, bool]], bool]:
    """A row for each topic, as (id, topic, token, active). Also whether email can be sent."""
    # Never activate outbound SMS directly from unauthenticated public signups without verification.
    sms_enabled = False
    subs: list[tuple[int, str, str, bool]] = []
    with pool.connection() as conn, conn.transaction():
        # Addresses nobody confirmed are dropped once their link has expired, rather than kept as personal data.
        # Someone who unsubscribed is kept, so that an import of an older list does not sign them up again. Only they
        # can take that back, by confirming: anyone can type their address here.
        conn.execute(
            "DELETE FROM public_subscriptions s WHERE NOT is_active AND unsubscribed_at IS NULL "
            "AND created_at < now() - make_interval(hours => %s) "
            "AND NOT EXISTS (SELECT 1 FROM subscription_confirm_tokens c WHERE c.subscription_id = s.id AND c.expires_at > now())",
            (_CONFIRM_LINK_HOURS,),
        )
        for t in topics:
            row = returned_row(conn.execute(
                "INSERT INTO public_subscriptions (email, topic, token, is_active, phone, sms_enabled) "
                "VALUES (%s, %s, %s, FALSE, %s, %s) "
                "ON CONFLICT (email, topic) DO UPDATE SET created_at = "  # asking again starts the time to confirm again
                "CASE WHEN public_subscriptions.is_active THEN public_subscriptions.created_at ELSE now() END "
                "RETURNING id, token, is_active",
                (email, t, secrets.token_urlsafe(24), phone, sms_enabled),
            ))
            subs.append((row["id"], t, row["token"], bool(row["is_active"])))
        smtp = None if is_demo_mode() else get_smtp_config(conn)
    return subs, bool(smtp)


def _confirmation_lines(base: str, pending: list[tuple[int, str, str, bool]], confirm_token: str) -> list[str]:
    return [
        f"Someone asked for public email alerts ({base}) to be sent to this address:",
        "",
        *(f"- {topic_label(t)}" for _, t, _, _ in pending),
        "",
        f"To start them, open this link and press Confirm: {base}/api/subscriptions/confirm?token={confirm_token}",
        "",
        f"The link works once and expires in {_CONFIRM_LINK_HOURS} hours. If you did not ask for this, ignore this email.",
    ]


def _send_confirmation(email: str, subs: list[tuple[int, str, str, bool]], base: str) -> bool:
    """One message with a link for what is new and a list of what is already on."""
    pending = [sub for sub in subs if not sub[3]]
    lines: list[str] = []
    tokens = []
    now = datetime.now(UTC)
    if pending:
        confirm_token = secrets.token_urlsafe(32)
        tokens = [(_hash_token(confirm_token), sub[0], now + timedelta(hours=_CONFIRM_LINK_HOURS)) for sub in pending]
        lines += _confirmation_lines(base, pending, confirm_token)
    active = [sub for sub in subs if sub[3]]
    if active:
        lines += [""] if lines else []
        lines.append(f"You already receive these public email alerts ({base}):")
        lines += [f"- {topic_label(t)} (Unsubscribe: {_unsubscribe_url(base, tok)})" for _, t, tok, _ in active]
    msg_body = "\n".join(lines)

    with pool.connection() as conn, conn.transaction():
        conn.execute("DELETE FROM subscription_confirm_tokens WHERE expires_at < %s", (now,))
        for token_row in tokens:
            conn.execute(
                "INSERT INTO subscription_confirm_tokens (token_hash, subscription_id, expires_at) VALUES (%s, %s, %s)",
                token_row,
            )
        return bool(send_direct_email(
            [email],
            "Confirm Your Public Email Alert Subscription" if pending else "Your Public Email Alerts",
            msg_body,
            conn=conn,
            expires_in=timedelta(hours=_CONFIRM_LINK_HOURS),
        ))


def _subscribe_answer(email: str, count: int, email_sent: bool, held_back: bool) -> str:
    if email_sent:
        # It does not say what the address receives already: anybody can type it.
        return f"We emailed {email} about {'this alert topic' if count == 1 else f'these {count} alert topics'}. New alerts start when you confirm them from that email."
    if held_back:
        return (
            f"We already sent several confirmation emails to {email}. "
            "Check your inbox and spam folder, or try again in an hour."
        )
    return (
        "We could not send a confirmation email right now, so your alerts are not active yet. "
        "Please try again later or contact City Hall."
    )


@router.post("/subscribe", response_model=SubscribeOut, response_model_exclude_unset=True)
def subscribe(body: SubscribeIn):
    email = body.email.lower()
    if not email:
        raise field_error("Please enter a valid email address", "email")
    chosen = _chosen_topics(body.topics)
    subs, has_smtp = _save_unconfirmed(email, chosen, re.sub(r"[^0-9+]", "", body.phone))

    base = email_base_url() if has_smtp else ""
    can_mail = bool(has_smtp and base)
    allowed_email = can_mail and check_public_confirm_email_rate_limit(email, "subscription")
    email_sent = _send_confirmation(email, subs, base) if allowed_email else False

    return {
        "email": email,
        "subscribed_topics": [t for _, t, _, _ in subs],
        "email_sent": email_sent,
        "message": _subscribe_answer(email, len(subs), email_sent, can_mail and not allowed_email),
    }


def _topic_list(topics: list[str]) -> str:
    return ", ".join(topic_label(t) for t in topics)


def _confirm_link_invalid():
    return email_link_page(
        "Confirmation Link Invalid",
        "This confirmation link has expired or was already used. If your alerts are not arriving, sign up again to get a new link.",
        status_code=404,
    )


@router.get("/confirm", response_class=HTMLResponse)
def confirm_subscription_page(token: str = Query("", max_length=128)):
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT s.email, s.topic FROM subscription_confirm_tokens c "
            "JOIN public_subscriptions s ON s.id = c.subscription_id "
            "WHERE c.token_hash = %s AND c.expires_at > now() ORDER BY s.id",
            (_hash_token(token),),
        ).fetchall()
    if not rows:
        return _confirm_link_invalid()
    return email_link_page(
        "Confirm Email Alerts",
        f"Send {_topic_list([r['topic'] for r in rows])} alerts to {rows[0]['email']}?",
        action=f"/api/subscriptions/confirm?{urlencode({'token': token.strip()})}",
        button="Confirm",
    )


@router.post("/confirm", response_class=HTMLResponse)
def confirm_subscription(request: Request, token: str = Query("", max_length=128)):
    enforce_visitor_limit(request, "subscriptions_confirm", 30, 60)
    with pool.connection() as conn, conn.transaction():
        rows = conn.execute(
            "WITH used AS (DELETE FROM subscription_confirm_tokens WHERE token_hash = %s RETURNING subscription_id, expires_at) "
            "UPDATE public_subscriptions s SET is_active = TRUE, unsubscribed_at = NULL FROM used "
            "WHERE s.id = used.subscription_id AND used.expires_at > now() RETURNING s.email, s.topic",
            (_hash_token(token),),
        ).fetchall()
    if not rows:
        return _confirm_link_invalid()
    return email_link_page(
        "Subscription Confirmed", f"{rows[0]['email']} is now subscribed to {_topic_list([r['topic'] for r in rows])} alerts."
    )


def _unsubscribe_link_invalid():
    return email_link_page(
        "Subscription Not Found", "This unsubscribe link is invalid or the subscription was already removed.", status_code=404
    )


@router.get("/unsubscribe", response_class=HTMLResponse)
def unsubscribe_page(token: str = Query("", max_length=128)):
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT email, topic, is_active FROM public_subscriptions WHERE token = %s", (token.strip(),)
        ).fetchone()
    if not row:
        return _unsubscribe_link_invalid()
    if not row["is_active"]:
        return email_link_page("Not Subscribed", f"{row['email']} does not receive {_topic_list([row['topic']])} alerts.")
    return email_link_page(
        "Unsubscribe",
        f"Stop sending {_topic_list([row['topic']])} alerts to {row['email']}?",
        action=f"/api/subscriptions/unsubscribe?{urlencode({'token': token.strip()})}",
        button="Unsubscribe",
    )


# Also the RFC 8058 one-click target: mail programs POST here with the body "List-Unsubscribe=One-Click".
@router.post("/unsubscribe", response_class=HTMLResponse)
def unsubscribe(request: Request, token: str = Query("", max_length=128)):
    enforce_visitor_limit(request, "subscriptions_unsubscribe", 30, 60)
    with pool.connection() as conn, conn.transaction():
        row = conn.execute(
            "UPDATE public_subscriptions SET is_active = FALSE, unsubscribed_at = now() WHERE token = %s RETURNING email, topic, id",
            (token.strip(),),
        ).fetchone()
        if row:
            conn.execute("DELETE FROM subscription_confirm_tokens WHERE subscription_id = %s", (row["id"],))
    if not row:
        return _unsubscribe_link_invalid()
    return email_link_page("Unsubscribed", f"{row['email']} has been unsubscribed from {_topic_list([row['topic']])} alerts.")


@router.get("", response_model=SubscriberDataOut, response_model_exclude_unset=True)
def list_subscribers(
    response: Response,
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _: dict = Depends(require_admin),
):
    with pool.connection() as conn:
        cnt_rows = conn.execute(
            "SELECT topic, COUNT(*) AS subscribers FROM public_subscriptions WHERE is_active = TRUE GROUP BY topic"
        ).fetchall()
        total = returned_row(conn.execute("SELECT COUNT(*) FROM public_subscriptions"))[0]
        user_count = returned_row(conn.execute(
            "SELECT COUNT(DISTINCT LOWER(BTRIM(email))) FROM users WHERE is_active = TRUE AND BTRIM(email) <> ''"
        ))[0]
        rows = conn.execute(
            "SELECT id, email, topic, is_active, unsubscribed_at IS NOT NULL AS unsubscribed, created_at "
            "FROM public_subscriptions ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s",
            (limit + 1, offset),
        ).fetchall()
        rows = cut_page(response, rows, limit, offset)
    topics = _topics()
    counts: dict[str, int] = dict.fromkeys(topics, 0)
    for db_row in cnt_rows:
        topic_id, cnt = db_row["topic"], db_row["subscribers"]
        if topic_id in counts:
            counts[topic_id] = int(cnt)
    subs = [
        {
            "id": r["id"],
            "email": r["email"],
            "topic": r["topic"],
            "topic_label": topic_label(r["topic"]),
            "is_active": bool(r["is_active"]),
            "unsubscribed": r["unsubscribed"],
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        }
        for r in rows
    ]
    return {"topics": _topic_answers(topics), "counts": counts, "subscribers": subs, "total": int(total), "user_count": int(user_count)}


class BulletinIn(BaseModel):
    topic: str = Field("all", max_length=40)
    subject: RequiredText = Field(..., max_length=200)
    body: RequiredText = Field(..., max_length=10000)
    link_path: str = Field("", max_length=500)


def bulletin_module(topic: str, user: dict) -> str:
    """The module of a bulletin's topic, after checking that this person may write to its subscribers."""
    mod_id = ""
    req_perms = ["*"]  # everyone who signed up for anything, or all user accounts, can be written to only by an administrator
    if topic not in ("all", "users"):
        if topic not in (topics := _topics()):
            raise HTTPException(status_code=400, detail="Invalid subscriber topic")
        mod_id, about = topics[topic]
        req_perms.append(about.permission)
    if mod_id and not is_module_enabled(mod_id):
        raise HTTPException(status_code=404, detail=f'Module "{mod_id}" is disabled')
    if not any(has_permission(user, p) for p in req_perms):
        raise HTTPException(status_code=403, detail=f"Insufficient permissions to send bulletins for topic '{topic}'")
    return mod_id


def active_user_emails(conn: Conn) -> list[str]:
    """Distinct email addresses for all active DocketHall user accounts."""
    rows = conn.execute("SELECT DISTINCT ON (LOWER(BTRIM(email))) BTRIM(email) AS email FROM users WHERE is_active = TRUE AND BTRIM(email) <> '' ORDER BY LOWER(BTRIM(email)), id DESC").fetchall()
    return [r["email"] for r in rows]


def _bulletin_recipients(topic: str) -> list[Row]:
    with pool.connection() as conn:
        if not get_smtp_config(conn):
            raise HTTPException(status_code=400, detail="Outgoing SMTP email is not configured/enabled")
        if topic == "users":
            rows = conn.execute("SELECT DISTINCT ON (LOWER(BTRIM(email))) BTRIM(email) AS email, '' AS token FROM users WHERE is_active = TRUE AND BTRIM(email) <> '' ORDER BY LOWER(BTRIM(email)), id DESC").fetchall()
        elif topic == "all":
            rows = conn.execute("SELECT DISTINCT ON (email) email, token FROM public_subscriptions WHERE is_active = TRUE ORDER BY email, id DESC").fetchall()
        else:
            rows = conn.execute("SELECT email, token FROM public_subscriptions WHERE topic = %s AND is_active = TRUE", (topic,)).fetchall()
    if not rows:
        raise HTTPException(status_code=400, detail="No active DocketHall users with an email address found" if topic == "users" else "No active subscribers found for the selected topic")
    return rows


def _full_bulletin_link(link: str, base: str) -> str:
    if not link:
        return ""
    return link if link.lower().startswith(("http://", "https://")) else (f"{base}{link}" if base else "")


def _queue_bulletin(rows: list[Row], subject: str, message: str, link: str, base: str, topic: str, module_id: str, actor: str) -> None:
    text = f"{message}\n\nMore details: {link}" if link else message
    with pool.connection() as conn, conn.transaction():
        if topic == "users":
            body = f"{text}\n\n---\nYou received this message because you have an active account with {city_hall(conn)}."
            for reader in rows:
                outbox.enqueue(conn, "email", {"to": [reader["email"]], "subject": subject, "body": body}, label="subscription:users", recipient=reader["email"], subject=subject, module_id=module_id)
        else:
            _queue_subscriber_emails(conn, rows, base, subject, text, topic=topic, module_id=module_id)
        record_audit(actor, "subscription.bulletin_sent", "public_subscriptions", topic, f"Topic={topic}, recipients={len(rows)}, subject={subject}", conn=conn)


@router.post("/bulletin", response_model=MailQueuedOut, response_model_exclude_unset=True)
def send_email_bulletin(body: BulletinIn, user: dict = Depends(_require_bulletin_writer)):
    require_not_demo_mode("Sending email bulletins")
    subj, msg_body, topic = body.subject, body.body, (body.topic or "all").strip()
    mod_id, clean_link = bulletin_module(topic, user), web_address(body.link_path, "link_path", or_page=True)
    rows = _bulletin_recipients(topic)
    audience_desc = "everyone with an active DocketHall account" if topic == "users" else ("everyone signed up for any topic" if topic == "all" else f"everyone signed up for {topic_label(topic)}")
    ask_first("bulletin", f'Send the bulletin "{subj}" to {len(rows)} {"person" if len(rows) == 1 else "people"}?', because=f"It goes to {audience_desc}. A sent email cannot be recalled.", button="Send Bulletin")
    base = email_base_url()
    # audit-exempt: _queue_bulletin calls record_audit()
    _queue_bulletin(rows, subj, msg_body, _full_bulletin_link(clean_link, base), base, topic, mod_id, user["username"])
    return {"queued": True, "recipient_count": len(rows)}


@router.delete("/{sub_id}", response_model=OkOut, response_model_exclude_unset=True)
def delete_subscriber(sub_id: int, user: dict = Depends(require_admin)):
    require_not_demo_mode("Deleting subscribers")
    with pool.connection() as conn:
        row = conn.execute(
            "DELETE FROM public_subscriptions WHERE id = %s RETURNING id, email, topic", (sub_id,)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Subscriber not found")
        record_audit(
            user["username"],
            "subscription.deleted",
            "public_subscriptions",
            str(sub_id),
            f"Deleted subscriber #{sub_id} ({row['email']}, topic={row['topic']})",
            conn=conn,
        )
    return {"ok": True}


def import_subscribers(conn: Conn, topic: str, emails: list[str], *, dry_run: bool, username: str) -> tuple[int, int]:
    """Insert deduplicated active subscribers into ``topic`` without sending confirmation emails."""
    from ..text.words import counted

    existing = {r["email"].strip().lower() for r in conn.execute("SELECT email FROM public_subscriptions WHERE topic = %s", (topic,)).fetchall()}
    to_add = [em for em in emails if em.lower() not in existing]
    if not dry_run and to_add:
        for em in to_add:
            conn.execute("INSERT INTO public_subscriptions (email, topic, token, is_active) VALUES (%s, %s, %s, TRUE) ON CONFLICT (email, topic) DO NOTHING", (em, topic, secrets.token_urlsafe(24)))
        record_audit(username, "subscription.csv_imported", "public_subscriptions", topic, f"Imported {counted(len(to_add), 'subscriber')} to '{topic}' without confirmation emails, after confirming they agreed", conn=conn)
    return len(to_add), len(emails) - len(to_add)
