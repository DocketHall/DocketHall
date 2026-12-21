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
import logging
import re
import secrets
import threading
from html import escape as _html_escape

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from typing import Annotated
from pydantic import BaseModel, Field

from .audit import record_audit
from .auth import has_permission, is_demo_mode, require_not_demo_mode, require_permission
from .blog_utils import validate_optional_email
from .crypto import decrypt_secret
from .rate_limit import check_public_confirm_email_rate_limit
from .db import pool
from .integrations import _send_smtp_mail, get_app_base_url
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
"""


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
                    f"\n\nUnsubscribe from {_TOPIC_LABELS.get(topic, topic)}: {base}/api/subscriptions/unsubscribe?token={token}"
                    if base
                    else ""
                )
                full_body = f"{body}{view_line}{unsub_line}"
                try:
                    _send_smtp_mail(smtp_host, smtp_port, sender, app_pw, [email], subject, full_body, smtp_username=smtp_user)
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
    tokens_by_topic: list[tuple[str, str, bool]] = []
    with pool.connection() as conn, conn.transaction():
        for t in chosen:
            tok = secrets.token_urlsafe(24)
            row = conn.execute(
                "INSERT INTO public_subscriptions (email, topic, token, is_active, phone, sms_enabled) "
                "VALUES (%s, %s, %s, FALSE, %s, %s) "
                "ON CONFLICT (email, topic) DO UPDATE SET "
                "token = CASE WHEN public_subscriptions.is_active THEN public_subscriptions.token ELSE EXCLUDED.token END "
                "RETURNING token, is_active",
                (email, t, tok, phone, sms_enabled),
            ).fetchone()
            tokens_by_topic.append((t, row[0], bool(row[1])))
        smtp = None if is_demo_mode() else _get_smtp_config(conn)

    email_sent = False
    if smtp:
        allowed_email = check_public_confirm_email_rate_limit(email)
    else:
        allowed_email = False
    if smtp and allowed_email:
        base = get_app_base_url(request, require_configured=True)
        smtp_host, smtp_port, sender, app_pw, smtp_user = smtp
        header_line = (
            f"Please confirm your DocketHall public email alert subscription ({base}):"
            if base
            else "Please confirm your DocketHall public email alert subscription:"
        )
        lines = [header_line, ""]
        for t, tok, already_active in tokens_by_topic:
            label = _TOPIC_LABELS.get(t, t)
            if base and not already_active:
                lines.append(f"- {label}: Confirm at {base}/api/subscriptions/confirm?token={tok}")
            elif base:
                lines.append(f"- {label}: Already active (Unsubscribe: {base}/api/subscriptions/unsubscribe?token={tok})")
            else:
                lines.append(f"- {label}")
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
        message = f"Confirmation email sent to {email} for {len(tokens_by_topic)} alert topic(s)."
    elif smtp and not allowed_email:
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
        "subscribed_topics": [t for t, _, _ in tokens_by_topic],
        "email_sent": email_sent,
        "message": message,
    }


_HTML_SECURITY_HEADERS = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'",
}


@router.get("/confirm", response_class=HTMLResponse)
def confirm_subscription(token: str = Query(..., min_length=8, max_length=128)):
    with pool.connection() as conn:
        row = conn.execute(
            "UPDATE public_subscriptions SET is_active = TRUE "
            "WHERE token = %s RETURNING email, topic",
            (token.strip(),),
        ).fetchone()
    if not row:
        return HTMLResponse(
            "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width, initial-scale=1'>"
            "<title>Confirmation Link Invalid — DocketHall</title></head>"
            "<body style='font-family:sans-serif;max-width:520px;margin:3rem auto;padding:1rem;'>"
            "<main><h1>Confirmation Link Invalid</h1><p>This confirmation link is invalid or expired.</p>"
            "<p><a href='/'>Return to DocketHall</a></p></main></body></html>",
            status_code=404,
            headers=_HTML_SECURITY_HEADERS,
        )
    label = _TOPIC_LABELS.get(row[1], row[1])
    return HTMLResponse(
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        "<title>Subscription Confirmed — DocketHall</title></head>"
        "<body style='font-family:sans-serif;max-width:520px;margin:3rem auto;padding:1rem;'>"
        f"<main><h1>Subscription Confirmed</h1><p><strong>{_html_escape(row[0])}</strong> is now subscribed to "
        f"<strong>{_html_escape(label)}</strong> alerts.</p>"
        "<p><a href='/'>Return to DocketHall Public Portal</a></p></main></body></html>",
        headers=_HTML_SECURITY_HEADERS,
    )


@router.get("/unsubscribe", response_class=HTMLResponse)
def unsubscribe(token: str = Query(..., min_length=8, max_length=128)):
    with pool.connection() as conn:
        row = conn.execute(
            "UPDATE public_subscriptions SET is_active = FALSE "
            "WHERE token = %s RETURNING email, topic",
            (token.strip(),),
        ).fetchone()
    if not row:
        return HTMLResponse(
            "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width, initial-scale=1'>"
            "<title>Subscription Not Found — DocketHall</title></head>"
            "<body style='font-family:sans-serif;max-width:520px;margin:3rem auto;padding:1rem;'>"
            "<main><h1>Subscription Not Found</h1><p>This unsubscribe link is invalid or already removed.</p>"
            "<p><a href='/'>Return to DocketHall</a></p></main></body></html>",
            status_code=404,
            headers=_HTML_SECURITY_HEADERS,
        )
    label = _TOPIC_LABELS.get(row[1], row[1])
    return HTMLResponse(
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        "<title>Unsubscribed — DocketHall</title></head>"
        "<body style='font-family:sans-serif;max-width:520px;margin:3rem auto;padding:1rem;'>"
        f"<main><h1>Unsubscribed</h1><p><strong>{_html_escape(row[0])}</strong> has been unsubscribed from "
        f"<strong>{_html_escape(label)}</strong> alerts.</p>"
        "<p><a href='/'>Return to DocketHall Public Portal</a></p></main></body></html>",
        headers=_HTML_SECURITY_HEADERS,
    )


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
                    unsub_url = f"{base}/api/subscriptions/unsubscribe?token={tok}"
                    parts.append(f"---\nUnsubscribe: {unsub_url}")
                _send_smtp_mail(smtp_host, smtp_port, sender, app_pw, [em], subj, "\n\n".join(parts), smtp_username=smtp_user)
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
