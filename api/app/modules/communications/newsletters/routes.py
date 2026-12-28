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

"""API routes for sending newsletters and emails to lists and DocketHall groups."""
from __future__ import annotations

from datetime import date
import json
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .... import email_layout, mail_server, newsletter_digest_layout, newsletter_digests, outbox, subscriptions
from ....ask_first import ask_first
from ....audit import record_audit
from ....auth.config import require_not_demo_mode
from ....auth.sessions import require_permission
from ....bounded_types import RequiredText
from ....db import pool
from ....rows import returned_row
from ....site_settings.contact import city_hall
from ....site_settings.queries import load_site_settings
from ....web_addresses import web_address
from ....words import counted
from . import audiences as aud

router = APIRouter(prefix="/api/communications/newsletters", tags=["communications"])


class GroupSendIn(BaseModel):
    audiences: list[Annotated[str, Field(max_length=200)]] = Field(..., min_length=1, max_length=50)
    subject: RequiredText = Field(..., max_length=200)
    body: RequiredText = Field(..., max_length=10000)
    link_path: str = Field("", max_length=500)


class DigestCreateIn(BaseModel):
    window_start: date
    window_end: date
    topic: str = Field(default="all", max_length=200)
    subject: str = Field(default="", max_length=200)
    subtitle: str = Field(default="", max_length=200)
    note: str = Field(default="", max_length=4000)
    sections: list[dict] | None = Field(default=None, max_length=20)


class DigestEditIn(BaseModel):
    subject: str | None = Field(default=None, max_length=200)
    subtitle: str | None = Field(default=None, max_length=200)
    topic: str | None = Field(default=None, max_length=200)
    sections: list[dict] | None = Field(default=None, max_length=20)


def _split_audiences(topic_str: str) -> list[str]:
    return [part.strip() for part in (topic_str or "all").split(",") if part.strip()]


@router.get("/audiences")
def get_audiences(_: dict = Depends(require_permission("newsletters.manage"))):
    with pool.connection() as conn:
        return aud.list_audiences(conn)


@router.post("/send")
def send_to_audiences(
    body: GroupSendIn,
    user: dict = Depends(require_permission("newsletters.manage")),
):
    require_not_demo_mode("Sending newsletter or group email")
    clean_link = web_address(body.link_path, "link_path", or_page=True)
    selected = list(dict.fromkeys(a.strip() for a in body.audiences if a.strip()))
    if not selected:
        raise HTTPException(status_code=400, detail="Choose at least one list or group.")

    with pool.connection() as conn:
        if not mail_server.get_smtp_config(conn):
            raise HTTPException(status_code=400, detail="Outgoing SMTP email is not configured/enabled")
        recipients = aud.resolve_recipients(conn, selected)

    if not recipients:
        raise HTTPException(status_code=400, detail="No email addresses found for the selected lists or groups.")

    labels = ", ".join(aud.audience_label(a) for a in selected)
    ask_first(
        "newsletter_send",
        f'Send "{body.subject}" to {counted(len(recipients), "recipient")}?',
        because=f"It goes to {labels}. A sent email cannot be recalled.",
        button="Send Email",
    )

    base = email_layout.resolve_email_base_url()
    extra_link = subscriptions._full_bulletin_link(clean_link, base)
    text = f"{body.body}\n\nMore details: {extra_link}" if extra_link else body.body

    with pool.connection() as conn, conn.transaction():
        office = city_hall(conn)
        for email, token in recipients:
            if token:
                footer = subscriptions._how_to_stop("all", base, token, office)
                payload: dict = {
                    "to": [email],
                    "subject": body.subject,
                    "body": f"{text}\n\n---\n{footer}",
                    "headers": subscriptions._one_click_headers(base, token),
                    "subscription_token": token,
                }
            else:
                payload = {
                    "to": [email],
                    "subject": body.subject,
                    "body": f"{text}\n\n---\nYou received this message from {office}.",
                }
            outbox.enqueue(
                conn,
                "email",
                payload,
                label="newsletter_group",
                recipient=email,
                subject=body.subject,
                module_id="communications",
            )
        record_audit(
            user["username"],
            "newsletter.sent",
            "public_subscriptions",
            ",".join(selected)[:64],
            f"Sent '{body.subject}' to {counted(len(recipients), 'recipient')} ({labels})",
            conn=conn,
        )
    return {"queued": True, "recipient_count": len(recipients)}


@router.get("/digests")
def list_digests(_: dict = Depends(require_permission("newsletters.manage"))):
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT * FROM newsletter_issues ORDER BY window_start DESC, id DESC LIMIT 50"
        ).fetchall()
    return {"digests": [newsletter_digests._issue_dict(r) for r in rows]}


@router.post("/digests/build")
def build_digest(
    body: DigestCreateIn,
    user: dict = Depends(require_permission("newsletters.manage")),
):
    require_not_demo_mode("Creating weekly digest draft")
    if body.window_end < body.window_start:
        raise HTTPException(status_code=400, detail="window_end must be on or after window_start")
    label = newsletter_digests._date_label(body.window_start, body.window_end)
    subtitle = body.subtitle.strip() or f"Weekly Announcements & Meetings \u00b7 {label}"
    subject = body.subject.strip() or f"City Announcements and Meetings for {label}"
    sections = body.sections if body.sections is not None else newsletter_digests._default_sections(body.note)
    topic_str = body.topic.strip() or "all"
    with pool.connection() as conn, conn.transaction():
        slug = newsletter_digests._make_slug(conn, body.window_start)
        row = returned_row(conn.execute(
            "INSERT INTO newsletter_issues (slug, topic, subject, subtitle, window_start, window_end, sections_json, created_by) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s) RETURNING *",
            (slug, topic_str, subject, subtitle,
             body.window_start, body.window_end, json.dumps(sections), user["username"]),
        ))
        record_audit(
            user["username"], "subscription.digest_built", "newsletter_issues", str(row["id"]),
            f"Built digest draft '{slug}'", conn=conn,
        )
    return newsletter_digests._issue_dict(row)


@router.put("/digests/{issue_id}")
def update_digest(
    issue_id: int,
    body: DigestEditIn,
    user: dict = Depends(require_permission("newsletters.manage")),
):
    require_not_demo_mode("Updating weekly digest draft")
    with pool.connection() as conn, conn.transaction():
        row = conn.execute("SELECT * FROM newsletter_issues WHERE id = %s FOR UPDATE", (issue_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Digest not found")
        if row["status"] == "sent":
            raise HTTPException(status_code=400, detail="Sent digests are frozen for the public archive")
        subject = body.subject.strip() if body.subject is not None else row["subject"]
        subtitle = body.subtitle.strip() if body.subtitle is not None else row["subtitle"]
        topic = body.topic.strip() if body.topic is not None else row["topic"]
        sections = json.dumps(body.sections) if body.sections is not None else json.dumps(row["sections_json"])
        updated = returned_row(conn.execute(
            "UPDATE newsletter_issues SET subject = %s, subtitle = %s, topic = %s, sections_json = %s::jsonb, "
            "updated_at = now() WHERE id = %s RETURNING *",
            (subject, subtitle, topic, sections, issue_id),
        ))
        record_audit(
            user["username"], "subscription.digest_updated", "newsletter_issues", str(issue_id),
            f"Updated digest draft '{updated['slug']}'", conn=conn,
        )
    return newsletter_digests._issue_dict(updated)


@router.post("/digests/{issue_id}/test")
def test_digest(
    issue_id: int,
    user: dict = Depends(require_permission("newsletters.manage")),
):
    # audit-exempt: sends a test preview only to the signed-in staff user without changing stored state
    require_not_demo_mode("Sending test digest")
    recipient = (user.get("email") or "").strip()
    if not recipient:
        raise HTTPException(status_code=400, detail="Your account has no email address configured")
    with pool.connection() as conn:
        row = conn.execute("SELECT * FROM newsletter_issues WHERE id = %s", (issue_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Digest not found")
        smtp = mail_server.get_smtp_config(conn)
        if not smtp:
            raise HTTPException(status_code=400, detail="Outgoing email is not set up")
        branding = load_site_settings(conn)
    base_url = email_layout.resolve_email_base_url()
    issue = newsletter_digests._issue_dict(row)
    archive_url = f"{base_url}/api/subscriptions/bulletins/{issue['slug']}"
    html_body = newsletter_digest_layout.render_digest_html(
        subject=issue["subject"], subtitle=issue["subtitle"], sections=issue["sections"],
        branding=branding, base_url=base_url, archive_url=archive_url,
    )
    text_body = newsletter_digest_layout.render_digest_text(
        subject=issue["subject"], subtitle=issue["subtitle"], sections=issue["sections"],
        archive_url=archive_url,
    )
    host, port, sender, password, username = smtp
    sender_name = " ".join(str(branding.get("city_title") or "").split())
    mail_server.send_smtp_mail(
        host, port, sender, password, [recipient], f"[TEST] {issue['subject']}", text_body,
        html_body=html_body, sender_name=sender_name, smtp_username=username,
    )
    return {"ok": True, "sent_to": recipient}


@router.post("/digests/{issue_id}/send")
def send_digest(
    issue_id: int,
    user: dict = Depends(require_permission("newsletters.manage")),
):
    require_not_demo_mode("Sending weekly digest")
    with pool.connection() as conn:
        preview = conn.execute("SELECT subject, topic, status FROM newsletter_issues WHERE id = %s", (issue_id,)).fetchone()
        if not preview:
            raise HTTPException(status_code=404, detail="Digest not found")
        if preview["status"] == "sent":
            raise HTTPException(status_code=400, detail="Digest has already been sent")
        selected = _split_audiences(preview["topic"])
        recipients = aud.resolve_recipients(conn, selected)
    labels = ", ".join(aud.audience_label(a) for a in selected)
    ask_first(
        "digest",
        f'Send "{preview["subject"]}" to {counted(len(recipients), "recipient")}?',
        because=f"It goes to {labels}. A sent weekly digest cannot be recalled.",
        button="Send Digest",
    )
    with pool.connection() as conn, conn.transaction():
        row = conn.execute("SELECT * FROM newsletter_issues WHERE id = %s FOR UPDATE", (issue_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Digest not found")
        if row["status"] == "sent":
            raise HTTPException(status_code=400, detail="Digest has already been sent")
        if not mail_server.get_smtp_config(conn):
            raise HTTPException(status_code=400, detail="Outgoing email is not set up")
        branding = load_site_settings(conn)
        issue = newsletter_digests._issue_dict(row)
        base_url = email_layout.resolve_email_base_url()
        archive_url = f"{base_url}/api/subscriptions/bulletins/{issue['slug']}"
        frozen_html = newsletter_digest_layout.render_digest_html(
            subject=issue["subject"], subtitle=issue["subtitle"], sections=issue["sections"],
            branding=branding, base_url=base_url, archive_url=archive_url,
        )
        frozen_text = newsletter_digest_layout.render_digest_text(
            subject=issue["subject"], subtitle=issue["subtitle"], sections=issue["sections"],
            archive_url=archive_url,
        )
        subs = aud.resolve_recipients(conn, _split_audiences(issue["topic"]))
        for sub_email, sub_token in subs:
            unsub_url = subscriptions._unsubscribe_url(base_url, sub_token) if sub_token else ""
            prefs_url = f"{base_url}/subscriptions" if sub_token else ""
            sub_html = newsletter_digest_layout.render_digest_html(
                subject=issue["subject"], subtitle=issue["subtitle"], sections=issue["sections"],
                branding=branding, base_url=base_url, archive_url=archive_url,
                unsubscribe_url=unsub_url, prefs_url=prefs_url,
            )
            sub_text = newsletter_digest_layout.render_digest_text(
                subject=issue["subject"], subtitle=issue["subtitle"], sections=issue["sections"],
                archive_url=archive_url, unsubscribe_url=unsub_url,
            )
            payload: dict = {
                "to": [sub_email],
                "subject": issue["subject"],
                "body": sub_text,
                "html_body": sub_html,
            }
            if sub_token:
                payload["headers"] = subscriptions._one_click_headers(base_url, sub_token)
                payload["subscription_token"] = sub_token
            outbox.enqueue(
                conn,
                "email",
                payload,
                label="newsletter_digest",
                recipient=sub_email,
                subject=issue["subject"],
                module_id="communications",
            )
        conn.execute(
            "UPDATE newsletter_issues SET status = 'sent', sent_at = now(), sent_by = %s, recipient_count = %s, "
            "rendered_html = %s, rendered_text = %s, updated_at = now() WHERE id = %s",
            (user["username"], len(subs), frozen_html, frozen_text, issue_id),
        )
        record_audit(
            user["username"], "subscription.digest_sent", "newsletter_issues", str(issue_id),
            f"Queued digest '{issue['slug']}' for {counted(len(subs), 'recipient')}", conn=conn,
        )
    return {"ok": True, "slug": issue["slug"], "recipient_count": len(subs)}
