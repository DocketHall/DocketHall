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
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from .... import subscriptions
from ....messages import email_layout, mail_server, outbox
from ....subscriptions import newsletter_digest_layout, newsletter_digests
from ....saving.ask_first import ask_first
from ....audit import record_audit
from ....auth.config import require_not_demo_mode
from ....auth.sessions import require_admin, require_permission
from ....values.bounded_types import RequiredText
from ....db import pool
from ....site_settings.contact import city_hall
from ....site_settings.queries import load_site_settings
from ....storage import file_types, read_upload
from ....values.web_addresses import web_address
from ....text.words import counted
from . import audiences as aud
from .staff_answers import (NewsletterAudiencesOut, DigestIssueOut, DigestListOut, DigestOut, DigestTestOut, MailchimpImportResultOut)
from ....subscriptions import MailQueuedOut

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
    sections: list[newsletter_digests.DigestSectionIn] | None = Field(default=None, max_length=20)


class DigestEditIn(BaseModel):
    subject: str | None = Field(default=None, max_length=200)
    subtitle: str | None = Field(default=None, max_length=200)
    topic: str | None = Field(default=None, max_length=200)
    sections: list[newsletter_digests.DigestSectionIn] | None = Field(default=None, max_length=20)


def _split_audiences(topic_str: str) -> list[str]:
    return [part.strip() for part in (topic_str or "all").split(",") if part.strip()]


def _may_access_audiences(user: dict, topic_str: str) -> bool:
    try:
        aud.check_may_send(user, _split_audiences(topic_str))
    except HTTPException:
        return False
    return True


@router.get("/audiences", response_model=NewsletterAudiencesOut, response_model_exclude_unset=True)
def get_audiences(user: dict = Depends(require_permission("newsletters.manage"))):
    with pool.connection() as conn:
        return aud.list_audiences(conn, user)


@router.post("/send", response_model=MailQueuedOut, response_model_exclude_unset=True)
def send_to_audiences(
    body: GroupSendIn,
    user: dict = Depends(require_permission("newsletters.manage")),
):
    require_not_demo_mode("Sending newsletter or group email")
    clean_link = web_address(body.link_path, "link_path", or_page=True)
    selected = list(dict.fromkeys(a.strip() for a in body.audiences if a.strip()))
    if not selected:
        raise HTTPException(status_code=400, detail="Choose at least one list or group.")
    aud.check_may_send(user, selected)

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
    newsletter_digests.count_digest_send(user)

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
            "subscription.bulletin_sent",
            "public_subscriptions",
            ",".join(selected)[:64],
            f"Sent '{body.subject}' to {counted(len(recipients), 'recipient')} ({labels})",
            conn=conn,
        )
    return {"queued": True, "recipient_count": len(recipients)}


@router.get("/digests", response_model=DigestListOut, response_model_exclude_unset=True)
def list_digests(user: dict = Depends(require_permission("newsletters.manage"))):
    with pool.connection() as conn:
        rows = newsletter_digests.list_digest_rows(conn)
    return {"digests": [d for d in rows if _may_access_audiences(user, d["topic"])]}


@router.post(
    "/digests/build", dependencies=[Depends(newsletter_digests._not_in_demo("Creating weekly digest draft"))],
    response_model=DigestIssueOut, response_model_exclude_unset=True,
)
def build_digest(
    body: DigestCreateIn,
    user: dict = Depends(require_permission("newsletters.manage")),
):
    require_not_demo_mode("Creating weekly digest draft")
    if body.window_end < body.window_start:
        raise HTTPException(status_code=400, detail="window_end must be on or after window_start")
    topic_str = body.topic.strip() or "all"
    aud.check_may_send(user, _split_audiences(topic_str))
    label = newsletter_digests._date_label(body.window_start, body.window_end)
    subtitle = body.subtitle.strip() or f"Weekly Announcements & Meetings \u00b7 {label}"
    subject = body.subject.strip() or f"City Announcements and Meetings for {label}"
    sections = (
        newsletter_digests.section_dicts(body.sections) if body.sections is not None
        else newsletter_digests._default_sections(body.note)
    )
    # audit-exempt: delegates to newsletter_digests.create_digest_draft which calls record_audit()
    with pool.connection() as conn, conn.transaction():
        return newsletter_digests.create_digest_draft(
            conn,
            topic=topic_str,
            subject=subject,
            subtitle=subtitle,
            window_start=body.window_start,
            window_end=body.window_end,
            sections=sections,
            username=user["username"],
        )


@router.put("/digests/{issue_id}", response_model=DigestIssueOut, response_model_exclude_unset=True)
def update_digest(
    issue_id: int,
    body: DigestEditIn,
    user: dict = Depends(require_permission("newsletters.manage")),
):
    require_not_demo_mode("Updating weekly digest draft")
    if body.topic is not None:
        aud.check_may_send(user, _split_audiences(body.topic))
    # audit-exempt: delegates to newsletter_digests.update_digest_draft which calls record_audit()
    with pool.connection() as conn, conn.transaction():
        existing = newsletter_digests.get_digest_row(conn, issue_id, for_update=True)
        if not existing:
            raise HTTPException(status_code=404, detail="Digest not found")
        aud.check_may_send(user, _split_audiences(existing["topic"]))
        return newsletter_digests.update_digest_draft(
            conn,
            issue_id,
            subject=body.subject,
            subtitle=body.subtitle,
            topic=body.topic,
            sections=newsletter_digests.section_dicts(body.sections) if body.sections is not None else None,
            username=user["username"],
        )


@router.post("/digests/{issue_id}/test", response_model=DigestTestOut, response_model_exclude_unset=True)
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
        issue = newsletter_digests.get_digest_row(conn, issue_id)
        if not issue:
            raise HTTPException(status_code=404, detail="Digest not found")
        aud.check_may_send(user, _split_audiences(issue["topic"]))
        smtp = mail_server.get_smtp_config(conn)
        if not smtp:
            raise HTTPException(status_code=400, detail="Outgoing email is not set up")
        branding = load_site_settings(conn)
    newsletter_digests.count_digest_test(user)
    base_url = email_layout.resolve_email_base_url()
    archive_url = newsletter_digests.archive_url(base_url, issue)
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


@router.post("/digests/{issue_id}/send", response_model=DigestOut, response_model_exclude_unset=True)
def send_digest(
    issue_id: int,
    user: dict = Depends(require_permission("newsletters.manage")),
):
    require_not_demo_mode("Sending weekly digest")
    with pool.connection() as conn, conn.transaction():
        # Locked before anything is checked, so that what is sent is what was checked and agreed to.
        issue = newsletter_digests.get_digest_row(conn, issue_id, for_update=True)
        if not issue:
            raise HTTPException(status_code=404, detail="Digest not found")
        if issue["status"] == "sent":
            raise HTTPException(status_code=400, detail="Digest has already been sent")
        selected = _split_audiences(issue["topic"])
        aud.check_may_send(user, selected)
        if not mail_server.get_smtp_config(conn):
            raise HTTPException(status_code=400, detail="Outgoing email is not set up")
        subs = aud.resolve_recipients(conn, selected)
        if not subs:
            raise HTTPException(status_code=400, detail="No email addresses found for the selected lists or groups.")
        labels = ", ".join(aud.audience_label(a) for a in selected)
        ask_first(
            "digest",
            f'Send "{issue["subject"]}" to {counted(len(subs), "recipient")}?',
            because=f"It goes to {labels}. A sent weekly digest cannot be recalled.",
            button="Send Digest",
            about=[issue["subtitle"], issue["sections"]],
        )
        newsletter_digests.count_digest_send(user)
        branding = load_site_settings(conn)
        base_url = email_layout.resolve_email_base_url()
        archive_url = newsletter_digests.archive_url(base_url, issue)
        frozen_html = newsletter_digest_layout.render_digest_html(
            subject=issue["subject"], subtitle=issue["subtitle"], sections=issue["sections"],
            branding=branding, base_url=base_url, archive_url=archive_url,
        )
        frozen_text = newsletter_digest_layout.render_digest_text(
            subject=issue["subject"], subtitle=issue["subtitle"], sections=issue["sections"],
            archive_url=archive_url,
        )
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
        # audit-exempt: delegates to newsletter_digests.mark_digest_sent which calls record_audit()
        newsletter_digests.mark_digest_sent(
            conn,
            issue_id,
            username=user["username"],
            recipient_count=len(subs),
            frozen_html=frozen_html,
            frozen_text=frozen_text,
            slug=issue["slug"],
        )
    return {"ok": True, "slug": issue["slug"], "recipient_count": len(subs)}


@router.post("/import-csv", response_model=MailchimpImportResultOut, response_model_exclude_unset=True)
async def import_mailchimp_csv(
    file: UploadFile = File(...),
    topic: str = Form("announcements", max_length=64),
    dry_run: bool = Form(True),
    consent_confirmed: bool = Form(False),
    user: dict = Depends(require_admin),
):
    require_not_demo_mode("Importing subscribers")
    if not dry_run:
        # Imported addresses skip the confirmation email that people who sign up themselves must answer.
        if not consent_confirmed:
            raise HTTPException(status_code=400, detail=newsletter_digests.IMPORT_CONSENT_NEEDED)
        ask_first(
            "import_subscribers",
            f'Import subscribers into "{topic.strip() or "announcements"}"?',
            because=(
                "Imported addresses are added as active subscribers without a confirmation email, "
                "and start receiving emails for this topic immediately."
            ),
            button="Import Subscribers",
        )
    raw = await read_upload(file, file_types.SPREADSHEET)
    try:
        parsed = newsletter_digest_layout.parse_mailchimp_csv(raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    clean_topic = topic.strip() or "announcements"
    # audit-exempt: delegates to subscriptions.import_subscribers which calls record_audit() on non-dry-run imports
    return await run_in_threadpool(
        newsletter_digests.import_subscribers, parsed, clean_topic, dry_run=dry_run, username=user["username"]
    )
