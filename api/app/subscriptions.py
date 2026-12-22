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
from concurrent.futures import ThreadPoolExecutor
import contextvars
from datetime import datetime, timedelta, timezone
import hashlib
import logging
import re
import secrets
import threading

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from typing import Annotated
from urllib.parse import urlencode
from pydantic import BaseModel, Field

from .audit import record_audit
from .auth import has_permission, is_demo_mode, require_not_demo_mode, require_permission
from .blog_utils import validate_optional_email
from .confirm_pages import email_link_page
from .crypto import decrypt_secret
from .rate_limit import check_public_confirm_email_rate_limit
from .db import pool
from .integrations import _send_smtp_mail, get_app_base_url
from .public_limits import enforce_visitor_limit
from .registry import get_enabled_module_ids, is_module_enabled

router = APIRouter(prefix="/api/subscriptions", tags=["subscriptions"])
logger = logging.getLogger(__name__)
_SUBSCRIPTION_EXECUTOR = ThreadPoolExecutor(max_workers=4, thread_name_prefix="sub-mail")
_SUBSCRIPTION_PENDING_SEM = threading.Semaphore(64)


def _submit_subscription_job(fn) -> bool:
    """Submit a background subscription mail job with bounded queue depth."""
    if not _SUBSCRIPTION_PENDING_SEM.acquire(blocking=False):
        logger.warning("Subscription mail queue full; dropping background job")
        return False
    ctx = contextvars.copy_context()

    def _wrapped() -> None:
        try:
            ctx.run(fn)
        finally:
            _SUBSCRIPTION_PENDING_SEM.release()

    try:
        _SUBSCRIPTION_EXECUTOR.submit(_wrapped)
        return True
    except Exception:
        _SUBSCRIPTION_PENDING_SEM.release()
        raise

PUBLIC_TOPICS = [
    {
        "id": "agendas",
        "module_id": "agendas",
        "label": "Meeting Agendas & Minutes",
        "description": "Get notified when finalized meeting agendas are published.",
    },
    {
        "id": "codification",
        "module_id": "codification",
        "label": "City Code Updates",
        "description": "Get notified when municipal code sections are added or amended.",
    },
    {
        "id": "records",
        "module_id": "records",
        "label": "Public Contracts & Records",
        "description": "Get notified when new public contracts, resolutions, or records are published.",
    },
    {
        "id": "notices",
        "module_id": "communications",
        "label": "News, Notices & Bids",
        "description": "Get notified when city news, public notices, RFPs/bids, or job postings are published.",
    },
    {
        "id": "blog",
        "module_id": "communications",
        "label": "City Blog & Community Articles",
        "description": "Get notified when new blog articles and community updates are published.",
    },
]
_VALID_TOPIC_IDS = {t["id"] for t in PUBLIC_TOPICS}
_TOPIC_LABELS = {t["id"]: t["label"] for t in PUBLIC_TOPICS}

SCHEMA = """
CREATE TABLE IF NOT EXISTS public_subscriptions (
    id          BIGSERIAL PRIMARY KEY,
    email       TEXT NOT NULL,
    topic       TEXT NOT NULL,
    token       TEXT NOT NULL UNIQUE,
    is_active   BOOLEAN NOT NULL DEFAULT TRUE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    phone       TEXT NOT NULL DEFAULT '',
    sms_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    UNIQUE (email, topic)
);
ALTER TABLE public_subscriptions ADD COLUMN IF NOT EXISTS phone TEXT NOT NULL DEFAULT '';
ALTER TABLE public_subscriptions ADD COLUMN IF NOT EXISTS sms_enabled BOOLEAN NOT NULL DEFAULT FALSE;
CREATE INDEX IF NOT EXISTS public_subs_topic_idx ON public_subscriptions(topic, is_active);
CREATE TABLE IF NOT EXISTS subscription_confirm_tokens (
    token_hash      TEXT NOT NULL,
    subscription_id BIGINT NOT NULL REFERENCES public_subscriptions(id) ON DELETE CASCADE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at      TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (token_hash, subscription_id)
);
CREATE INDEX IF NOT EXISTS subscription_confirm_tokens_sub_idx ON subscription_confirm_tokens(subscription_id);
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


def bootstrap() -> None:
    with pool.connection() as conn:
        conn.execute(SCHEMA)


def _get_smtp_config(conn) -> tuple[str, int, str, str, str] | None:
    row = conn.execute(
        "SELECT enabled, api_key, project_id, config "
        "FROM core_integrations WHERE provider = 'gmail_smtp'"
    ).fetchone()
    if not row or not row[0]:
        return None
    app_pw = decrypt_secret((row[1] or "").strip())
    sender = (row[2] or "").strip()
    cfg = row[3] if isinstance(row[3], dict) else {}
    if not sender or not app_pw:
        return None
    smtp_host = (cfg.get("smtp_host") or "smtp.gmail.com").strip()
    smtp_port = int(cfg.get("smtp_port") or 587)
    smtp_user = (cfg.get("smtp_username") or "").strip()
    return smtp_host, smtp_port, sender, app_pw, smtp_user


def notify_topic_subscribers(
    topic: str,
    subject: str,
    body: str,
    *,
    link_path: str = "",
    request: Request | None = None,
) -> None:
    """Best-effort background email to active public subscribers for a topic."""
    if topic not in _VALID_TOPIC_IDS or is_demo_mode():
        return
    base = get_app_base_url(request, require_configured=True)
    path = link_path if (not link_path or link_path.startswith("/")) else f"/{link_path}"
    view_line = f"\n\nView on the Public Portal: {base}{path}" if (base and path) else ""
    try:
        with pool.connection() as conn:
            smtp = _get_smtp_config(conn)
            rows = conn.execute(
                "SELECT email, token, phone, sms_enabled FROM public_subscriptions "
                "WHERE topic = %s AND is_active = TRUE",
                (topic,),
            ).fetchall()
    except Exception:
        logger.warning("Failed loading subscribers/SMTP config for topic %s", topic, exc_info=True)
        return

    if not rows:
        return

    import json as _json
    import os as _os
    import urllib.request as _urlreq

    sms_webhook = (_os.environ.get("SMS_WEBHOOK_URL") or "").strip()
    sms_phones = [r[2] for r in rows if r[3] and (r[2] or "").strip()]
    if not smtp and not (sms_webhook and sms_phones):
        return

    def _worker():
        if smtp:
            smtp_host, smtp_port, sender, app_pw, smtp_user = smtp
            for email, token, _, _ in rows:
                unsub_line = (
                    f"\n\nUnsubscribe from {_TOPIC_LABELS.get(topic, topic)}: {_unsubscribe_url(base, token)}"
                    if base
                    else ""
                )
                full_body = f"{body}{view_line}{unsub_line}"
                try:
                    _send_smtp_mail(
                        smtp_host, smtp_port, sender, app_pw, [email], subject, full_body,
                        smtp_username=smtp_user, extra_headers=_one_click_headers(base, token),
                    )
                except Exception:
                    logger.warning("Subscriber notification email failed for topic %s", topic, exc_info=True)
        if sms_webhook and sms_phones:
            try:
                payload = _json.dumps({
                    "phones": sms_phones,
                    "topic": topic,
                    "subject": subject,
                    "message": f"{subject}: {body[:160]}",
                }).encode("utf-8")
                from .external_search import ssrf_safe_urlopen

                req = _urlreq.Request(
                    sms_webhook,
                    data=payload,
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with ssrf_safe_urlopen(req, timeout=8, max_redirects=0):
                    pass
            except Exception:
                logger.warning("Subscriber SMS webhook failed for topic %s", topic, exc_info=True)

    _submit_subscription_job(_worker)


class SubscribeIn(BaseModel):
    email: str = Field(..., max_length=254)
    topics: list[Annotated[str, Field(max_length=500)]] = Field(..., max_length=20)
    phone: str = Field(default="", max_length=32)
    sms_enabled: bool = False


@router.get("/topics")
def list_public_topics():
    enabled = set(get_enabled_module_ids())
    return {
        "topics": [t for t in PUBLIC_TOPICS if t["module_id"] in enabled],
    }


@router.post("/subscribe")
def subscribe(body: SubscribeIn, request: Request):
    try:
        email = validate_optional_email(body.email).lower()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Please enter a valid email address") from exc
    if not email:
        raise HTTPException(status_code=400, detail="Please enter a valid email address")
    enabled = set(get_enabled_module_ids())
    allowed = {t["id"] for t in PUBLIC_TOPICS if t["module_id"] in enabled}
    chosen = [t for t in dict.fromkeys(body.topics) if t in allowed]
    if not chosen:
        raise HTTPException(status_code=400, detail="Please select at least one notification topic")

    phone = re.sub(r"[^0-9+]", "", (body.phone or "").strip())[:24]
    # Never activate outbound SMS directly from unauthenticated public signups without verification.
    sms_enabled = False
    subs: list[tuple[int, str, str, bool]] = []
    with pool.connection() as conn, conn.transaction():
        for t in chosen:
            row = conn.execute(
                "INSERT INTO public_subscriptions (email, topic, token, is_active, phone, sms_enabled) "
                "VALUES (%s, %s, %s, FALSE, %s, %s) "
                "ON CONFLICT (email, topic) DO UPDATE SET email = EXCLUDED.email "
                "RETURNING id, token, is_active",
                (email, t, secrets.token_urlsafe(24), phone, sms_enabled),
            ).fetchone()
            subs.append((row[0], t, row[1], bool(row[2])))
        smtp = None if is_demo_mode() else _get_smtp_config(conn)

    base = get_app_base_url(request, require_configured=True) if smtp else ""
    can_mail = bool(smtp and base)
    allowed_email = can_mail and check_public_confirm_email_rate_limit(email)
    email_sent = False
    if allowed_email:
        smtp_host, smtp_port, sender, app_pw, smtp_user = smtp
        pending = [sub for sub in subs if not sub[3]]
        lines = []
        if pending:
            confirm_token = secrets.token_urlsafe(32)
            now = datetime.now(timezone.utc)
            with pool.connection() as conn, conn.transaction():
                conn.execute("DELETE FROM subscription_confirm_tokens WHERE expires_at < %s", (now,))
                for sub_id, _, _, _ in pending:
                    conn.execute(
                        "INSERT INTO subscription_confirm_tokens (token_hash, subscription_id, expires_at) VALUES (%s, %s, %s)",
                        (_hash_token(confirm_token), sub_id, now + timedelta(hours=_CONFIRM_LINK_HOURS)),
                    )
            lines += [
                f"Someone asked for DocketHall public email alerts ({base}) to be sent to this address:",
                "",
                *(f"- {_TOPIC_LABELS.get(t, t)}" for _, t, _, _ in pending),
                "",
                f"To start them, open this link and press Confirm: {base}/api/subscriptions/confirm?token={confirm_token}",
                "",
                f"The link works once and expires in {_CONFIRM_LINK_HOURS} hours. If you did not ask for this, ignore this email.",
            ]
        active = [sub for sub in subs if sub[3]]
        if active:
            lines += [""] if lines else []
            lines.append(f"You already receive these DocketHall public email alerts ({base}):")
            lines += [f"- {_TOPIC_LABELS.get(t, t)} (Unsubscribe: {_unsubscribe_url(base, tok)})" for _, t, tok, _ in active]
        msg_body = "\n".join(lines)

        def _confirm():
            try:
                _send_smtp_mail(
                    smtp_host, smtp_port, sender, app_pw, [email],
                    "[DocketHall] Confirm Your Public Email Alert Subscription",
                    msg_body,
                    smtp_username=smtp_user,
                )
            except Exception:
                logger.warning("Subscriber confirmation email failed for %s", email, exc_info=True)

        email_sent = _submit_subscription_job(_confirm)

    if email_sent:
        message = f"Confirmation email sent to {email} for {len(subs)} alert topic(s)."
    elif can_mail and not allowed_email:
        message = (
            f"We already sent several confirmation emails to {email}. "
            "Check your inbox and spam folder, or try again in an hour."
        )
    else:
        message = (
            "We could not send a confirmation email right now, so your alerts are not active yet. "
            "Please try again later or contact City Hall."
        )
    return {
        "email": email,
        "subscribed_topics": [t for _, t, _, _ in subs],
        "email_sent": email_sent,
        "message": message,
    }


def _topic_list(topics: list[str]) -> str:
    return ", ".join(_TOPIC_LABELS.get(t, t) for t in topics)


def _confirm_link_invalid():
    return email_link_page(
        "Confirmation Link Invalid",
        "This confirmation link has expired or was already used. If your alerts are not arriving, sign up again to get a new link.",
        status_code=404,
    )


@router.get("/confirm", response_class=HTMLResponse)
def confirm_subscription_page(token: str = Query(..., min_length=8, max_length=128)):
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
        f"Send {_topic_list([r[1] for r in rows])} alerts to {rows[0][0]}?",
        action=f"/api/subscriptions/confirm?{urlencode({'token': token.strip()})}",
        button="Confirm",
    )


@router.post("/confirm", response_class=HTMLResponse)
def confirm_subscription(request: Request, token: str = Query(..., min_length=8, max_length=128)):
    enforce_visitor_limit(request, "subscriptions_confirm", 30, 60)
    with pool.connection() as conn, conn.transaction():
        rows = conn.execute(
            "WITH used AS (DELETE FROM subscription_confirm_tokens WHERE token_hash = %s RETURNING subscription_id, expires_at) "
            "UPDATE public_subscriptions s SET is_active = TRUE FROM used "
            "WHERE s.id = used.subscription_id AND used.expires_at > now() RETURNING s.email, s.topic",
            (_hash_token(token),),
        ).fetchall()
    if not rows:
        return _confirm_link_invalid()
    return email_link_page(
        "Subscription Confirmed", f"{rows[0][0]} is now subscribed to {_topic_list([r[1] for r in rows])} alerts."
    )


def _unsubscribe_link_invalid():
    return email_link_page(
        "Subscription Not Found", "This unsubscribe link is invalid or the subscription was already removed.", status_code=404
    )


@router.get("/unsubscribe", response_class=HTMLResponse)
def unsubscribe_page(token: str = Query(..., min_length=8, max_length=128)):
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT email, topic, is_active FROM public_subscriptions WHERE token = %s", (token.strip(),)
        ).fetchone()
    if not row:
        return _unsubscribe_link_invalid()
    if not row[2]:
        return email_link_page("Not Subscribed", f"{row[0]} does not receive {_topic_list([row[1]])} alerts.")
    return email_link_page(
        "Unsubscribe",
        f"Stop sending {_topic_list([row[1]])} alerts to {row[0]}?",
        action=f"/api/subscriptions/unsubscribe?{urlencode({'token': token.strip()})}",
        button="Unsubscribe",
    )


# Also the RFC 8058 one-click target: mail programs POST here with the body "List-Unsubscribe=One-Click".
@router.post("/unsubscribe", response_class=HTMLResponse)
def unsubscribe(request: Request, token: str = Query(..., min_length=8, max_length=128)):
    enforce_visitor_limit(request, "subscriptions_unsubscribe", 30, 60)
    with pool.connection() as conn, conn.transaction():
        row = conn.execute(
            "UPDATE public_subscriptions SET is_active = FALSE WHERE token = %s RETURNING email, topic, id",
            (token.strip(),),
        ).fetchone()
        if row:
            conn.execute("DELETE FROM subscription_confirm_tokens WHERE subscription_id = %s", (row[2],))
    if not row:
        return _unsubscribe_link_invalid()
    return email_link_page("Unsubscribed", f"{row[0]} has been unsubscribed from {_topic_list([row[1]])} alerts.")


@router.get("")
def list_subscribers(
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _: dict = Depends(require_permission("settings.manage")),
):
    with pool.connection() as conn:
        cnt_rows = conn.execute(
            "SELECT topic, COUNT(*) FROM public_subscriptions WHERE is_active = TRUE GROUP BY topic"
        ).fetchall()
        total = conn.execute("SELECT COUNT(*) FROM public_subscriptions").fetchone()[0]
        rows = conn.execute(
            "SELECT id, email, topic, is_active, created_at "
            "FROM public_subscriptions ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s",
            (limit, offset),
        ).fetchall()
    counts: dict[str, int] = {t["id"]: 0 for t in PUBLIC_TOPICS}
    for topic_id, cnt in cnt_rows:
        if topic_id in counts:
            counts[topic_id] = int(cnt)
    subs = [
        {
            "id": r[0],
            "email": r[1],
            "topic": r[2],
            "topic_label": _TOPIC_LABELS.get(r[2], r[2]),
            "is_active": bool(r[3]),
            "created_at": r[4].isoformat() if r[4] else None,
        }
        for r in rows
    ]
    return {"topics": PUBLIC_TOPICS, "counts": counts, "subscribers": subs, "total": int(total)}


class BulletinIn(BaseModel):
    topic: str = Field("all", max_length=40)
    subject: str = Field(..., max_length=200)
    body: str = Field(..., max_length=10000)
    link_path: str = Field("", max_length=500)


def _validate_bulletin_link(raw: str) -> str:
    raw_str = raw or ""
    if any(ord(c) < 32 or c == "\x7f" for c in raw_str) or "\\" in raw_str or "%5c" in raw_str.lower():
        raise HTTPException(status_code=400, detail="Invalid bulletin link URL")
    lp = raw_str.strip()
    if not lp:
        return ""
    low = lp.lower()
    if low.startswith(("http://", "https://")):
        return lp
    if lp.startswith("/") and not lp.startswith("//"):
        return lp
    raise HTTPException(status_code=400, detail="Bulletin link must start with https://, http://, or /")


_TOPIC_BULLETIN_POLICY: dict[str, tuple[str | None, tuple[str, ...]]] = {
    "all": (None, ("settings.manage",)),
    "agendas": ("agendas", ("agendas.manage", "settings.manage")),
    "codification": ("codification", ("codification.manage", "settings.manage")),
    "records": ("records", ("records.manage", "settings.manage")),
    "notices": ("communications", ("notices.manage", "settings.manage")),
    "blog": ("communications", ("blog.manage", "settings.manage")),
}


@router.post("/bulletin")
def send_email_bulletin(
    body: BulletinIn,
    request: Request,
    user: dict = Depends(
        require_permission(
            "settings.manage", "notices.manage", "agendas.manage", "blog.manage", "codification.manage", "records.manage"
        )
    ),
):
    require_not_demo_mode("Sending email bulletins")
    subj = body.subject.strip()
    msg_body = body.body.strip()
    if not subj or not msg_body:
        raise HTTPException(status_code=400, detail="Subject and message body are required")
    topic = (body.topic or "all").strip()
    policy = _TOPIC_BULLETIN_POLICY.get(topic)
    if policy is None:
        raise HTTPException(status_code=400, detail="Invalid subscriber topic")
    mod_id, req_perms = policy
    if mod_id and not is_module_enabled(mod_id):
        raise HTTPException(status_code=404, detail=f'Module "{mod_id}" is disabled')
    if not any(has_permission(user, p) for p in req_perms):
        raise HTTPException(status_code=403, detail=f"Insufficient permissions to send bulletins for topic '{topic}'")
    clean_link = _validate_bulletin_link(body.link_path)

    with pool.connection() as conn:
        smtp_cfg = _get_smtp_config(conn)
        if not smtp_cfg:
            raise HTTPException(status_code=400, detail="Outgoing SMTP email is not configured/enabled")
        if topic == "all":
            rows = conn.execute(
                "SELECT DISTINCT ON (email) email, token FROM public_subscriptions "
                "WHERE is_active = TRUE ORDER BY email, id DESC"
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT email, token FROM public_subscriptions WHERE topic = %s AND is_active = TRUE",
                (topic,),
            ).fetchall()
    if not rows:
        raise HTTPException(status_code=400, detail="No active subscribers found for the selected topic")

    smtp_host, smtp_port, sender, app_pw, smtp_user = smtp_cfg
    base = get_app_base_url(request, require_configured=True)
    extra_link = ""
    if clean_link:
        if clean_link.lower().startswith(("http://", "https://")):
            extra_link = clean_link
        elif base:
            extra_link = f"{base}{clean_link}"

    def _bg():
        for em, tok in rows:
            try:
                parts = [msg_body]
                if extra_link:
                    parts.append(f"More details: {extra_link}")
                if base:
                    unsub_url = _unsubscribe_url(base, tok)
                    parts.append(f"---\nUnsubscribe: {unsub_url}")
                _send_smtp_mail(
                    smtp_host, smtp_port, sender, app_pw, [em], subj, "\n\n".join(parts),
                    smtp_username=smtp_user, extra_headers=_one_click_headers(base, tok),
                )
            except Exception:
                logger.warning("Subscriber confirmation email failed for %s", em, exc_info=True)

    if not _submit_subscription_job(_bg):
        raise HTTPException(
            status_code=503,
            detail="Too many emails are waiting to be sent, so this bulletin was not sent. Try again in a few minutes.",
        )
    record_audit(
        user["username"],
        "subscription.bulletin_sent",
        "public_subscriptions",
        topic,
        f"Topic={topic}, recipients={len(rows)}, subject={subj}",
    )
    return {"queued": True, "recipient_count": len(rows)}


@router.delete("/{sub_id}")
def delete_subscriber(sub_id: int, user: dict = Depends(require_permission("settings.manage"))):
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
        f"Deleted subscriber #{sub_id} ({row[1]}, topic={row[2]})",
    )
    return {"ok": True}
