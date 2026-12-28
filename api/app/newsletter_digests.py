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

"""Weekly city digest drafts, public archive, and Mailchimp subscriber CSV import."""
from __future__ import annotations

from datetime import date
import json
import re
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field

from . import csv_utils, dates, email_layout, mail_server, newsletter_digest_layout, outbox, subscriptions
from .ask_first import ask_first
from .audit import record_audit
from .auth.config import require_not_demo_mode
from .auth.sessions import require_admin
from .db import pool
from .email_addresses import validate_optional_email
from .rows import Conn, returned_row
from .site_settings.queries import load_site_settings
from .storage import file_types, read_upload
from .words import counted

router = APIRouter(prefix="/api/subscriptions", tags=["subscriptions"])
public_router = APIRouter(prefix="/api/subscriptions", tags=["subscriptions"])

TABLES = """
CREATE TABLE newsletter_issues (
    id              BIGSERIAL PRIMARY KEY,
    slug            TEXT NOT NULL UNIQUE,
    topic           TEXT NOT NULL DEFAULT 'announcements',
    subject         TEXT NOT NULL,
    subtitle        TEXT NOT NULL DEFAULT '',
    window_start    DATE NOT NULL,
    window_end      DATE NOT NULL,
    sections_json   JSONB NOT NULL DEFAULT '[]'::jsonb,
    rendered_html   TEXT NOT NULL DEFAULT '',
    rendered_text   TEXT NOT NULL DEFAULT '',
    status          TEXT NOT NULL DEFAULT 'draft'
        CONSTRAINT newsletter_issues_status_allowed CHECK (status IN ('draft', 'scheduled', 'sent')),
    scheduled_for   TIMESTAMPTZ,
    sent_at         TIMESTAMPTZ,
    recipient_count INTEGER NOT NULL DEFAULT 0,
    created_by      TEXT NOT NULL DEFAULT '',
    sent_by         TEXT NOT NULL DEFAULT '',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX newsletter_issues_status_idx ON newsletter_issues (status, window_start DESC);
"""

_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,80}$")

# Audiences that are DocketHall accounts or staff, not people who signed up for a mailing list.
GROUP_PREFIXES = ("role:", "board:", "dept:")


def is_group_audience(audience_id: str) -> bool:
    return audience_id == "users" or audience_id.startswith(GROUP_PREFIXES)


def archive_is_public(topic: str) -> bool:
    """Whether a sent digest gets a public archive page: not when it went only to DocketHall groups."""
    audiences = [part.strip() for part in (topic or "").split(",") if part.strip()]
    return not audiences or not all(is_group_audience(a) for a in audiences)


def archive_url(base_url: str, issue: dict) -> str:
    """The public page of a digest, or "" when it has none, so that its emails do not link to one."""
    if not archive_is_public(issue["topic"]):
        return ""
    return f"{base_url}/api/subscriptions/bulletins/{issue['slug']}"


class DigestItemIn(BaseModel):
    """One announcement, event, meeting or note. Every field is shown escaped, and a link only if it is http(s)."""
    model_config = ConfigDict(extra="forbid")

    title: str = Field(default="", max_length=200)
    when: str = Field(default="", max_length=200)
    location: str = Field(default="", max_length=200)
    status: Literal["", "special", "rescheduled", "cancelled"] = ""
    body: str = Field(default="", max_length=4000)
    url: str = Field(default="", max_length=500)


class DigestSectionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["announcements", "events", "meetings", "note"]
    heading: str = Field(default="", max_length=200)
    items: list[DigestItemIn] = Field(default_factory=list, max_length=30)


def section_dicts(sections: list[DigestSectionIn] | None) -> list[dict] | None:
    """Sections as they are stored, or None when a change leaves them as they are."""
    return None if sections is None else [section.model_dump() for section in sections]


class DigestBuildIn(BaseModel):
    window_start: date
    window_end: date
    topic: str = Field(default="announcements", max_length=64)
    subject: str = Field(default="", max_length=200)
    subtitle: str = Field(default="", max_length=200)
    note: str = Field(default="", max_length=4000)
    sections: list[DigestSectionIn] | None = Field(default=None, max_length=20)


class DigestUpdateIn(BaseModel):
    subject: str | None = Field(default=None, max_length=200)
    subtitle: str | None = Field(default=None, max_length=200)
    topic: str | None = Field(default=None, max_length=64)
    sections: list[DigestSectionIn] | None = Field(default=None, max_length=20)


def _date_label(start: date, end: date) -> str:
    return f"{dates.long_date(start)} \u2013 {dates.long_date(end)}"


def _not_in_demo(action: str):
    def _dep() -> None:
        require_not_demo_mode(action)
    return _dep


def _default_sections(note: str = "") -> list[dict]:
    """Empty digest section scaffold; staff or module feeds populate the items."""
    sections: list[dict] = [
        {"kind": "announcements", "heading": "Announcements", "items": []},
        {"kind": "events", "heading": "Events", "items": []},
        {"kind": "meetings", "heading": "Meetings at City Hall \u2014 All are welcome", "items": []},
    ]
    if note.strip():
        sections.append({"kind": "note", "heading": "Did You Know?", "items": [{"body": note.strip()}]})
    return sections


def _make_slug(conn: Conn, window_start: date) -> str:
    base = window_start.isoformat()
    slug = base
    n = 2
    while conn.execute("SELECT 1 FROM newsletter_issues WHERE slug = %s", (slug,)).fetchone():
        slug = f"{base}-{n}"
        n += 1
    return slug


def _issue_dict(row) -> dict:
    sections = row["sections_json"]
    if isinstance(sections, str):
        sections = json.loads(sections)
    return {
        "id": row["id"],
        "slug": row["slug"],
        "topic": row["topic"],
        "subject": row["subject"],
        "subtitle": row["subtitle"],
        "window_start": row["window_start"].isoformat() if row["window_start"] else "",
        "window_end": row["window_end"].isoformat() if row["window_end"] else "",
        "sections": sections if isinstance(sections, list) else [],
        "status": row["status"],
        "archive_public": archive_is_public(row["topic"]),
        "sent_at": row["sent_at"].isoformat() if row["sent_at"] else None,
        "recipient_count": int(row["recipient_count"] or 0),
        "created_by": row["created_by"],
        "sent_by": row["sent_by"],
        "created_at": row["created_at"].isoformat() if row["created_at"] else "",
    }


def list_digest_rows(conn: Conn, limit: int = 50) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM newsletter_issues ORDER BY window_start DESC, id DESC LIMIT %s", (limit,)
    ).fetchall()
    return [_issue_dict(r) for r in rows]


def get_digest_row(conn: Conn, issue_id: int, *, for_update: bool = False) -> dict | None:
    suffix = " FOR UPDATE" if for_update else ""
    row = conn.execute(f"SELECT * FROM newsletter_issues WHERE id = %s{suffix}", (issue_id,)).fetchone()
    return _issue_dict(row) if row else None


def subscription_audience_counts(conn: Conn) -> tuple[int, dict[str, int]]:
    """Return ``(distinct_active_subscribers, {topic: count})``."""
    sub_counts_rows = conn.execute(
        "SELECT topic, COUNT(*) AS n FROM public_subscriptions WHERE is_active = TRUE GROUP BY topic"
    ).fetchall()
    all_subs = int(returned_row(conn.execute(
        "SELECT COUNT(DISTINCT LOWER(BTRIM(email))) FROM public_subscriptions WHERE is_active = TRUE"
    ))[0])
    return all_subs, {r["topic"]: int(r["n"]) for r in sub_counts_rows}


def subscription_emails_for_topic(conn: Conn, topic: str) -> list[tuple[str, str]]:
    """Return ``(email, unsubscribe_token)`` pairs for ``'all'`` or a single topic."""
    if topic == "all":
        rows = conn.execute(
            "SELECT DISTINCT ON (LOWER(BTRIM(email))) BTRIM(email) AS email, token FROM public_subscriptions "
            "WHERE is_active = TRUE ORDER BY LOWER(BTRIM(email)), id DESC"
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT BTRIM(email) AS email, token FROM public_subscriptions "
            "WHERE topic = %s AND is_active = TRUE ORDER BY id",
            (topic,),
        ).fetchall()
    return [(r["email"], r["token"]) for r in rows]


def create_digest_draft(
    conn: Conn,
    *,
    topic: str,
    subject: str,
    subtitle: str,
    window_start: date,
    window_end: date,
    sections: list[dict],
    username: str,
) -> dict:
    slug = _make_slug(conn, window_start)
    row = returned_row(conn.execute(
        "INSERT INTO newsletter_issues (slug, topic, subject, subtitle, window_start, window_end, sections_json, created_by) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s) RETURNING *",
        (slug, topic, subject, subtitle, window_start, window_end, json.dumps(sections), username),
    ))
    record_audit(
        username, "subscription.digest_built", "newsletter_issues", str(row["id"]),
        f"Built digest draft '{slug}'", conn=conn,
    )
    return _issue_dict(row)


def update_digest_draft(
    conn: Conn,
    issue_id: int,
    *,
    subject: str | None = None,
    subtitle: str | None = None,
    topic: str | None = None,
    sections: list[dict] | None = None,
    username: str,
) -> dict:
    row = conn.execute("SELECT * FROM newsletter_issues WHERE id = %s FOR UPDATE", (issue_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Digest not found")
    if row["status"] == "sent":
        raise HTTPException(status_code=400, detail="Sent digests are frozen for the public archive")
    new_subject = subject.strip() if subject is not None else row["subject"]
    new_subtitle = subtitle.strip() if subtitle is not None else row["subtitle"]
    new_topic = topic.strip() if topic is not None else row["topic"]
    new_sections = json.dumps(sections) if sections is not None else json.dumps(row["sections_json"])
    updated = returned_row(conn.execute(
        "UPDATE newsletter_issues SET subject = %s, subtitle = %s, topic = %s, sections_json = %s::jsonb, "
        "updated_at = now() WHERE id = %s RETURNING *",
        (new_subject, new_subtitle, new_topic, new_sections, issue_id),
    ))
    record_audit(
        username, "subscription.digest_updated", "newsletter_issues", str(issue_id),
        f"Updated digest draft '{updated['slug']}'", conn=conn,
    )
    return _issue_dict(updated)


def mark_digest_sent(
    conn: Conn,
    issue_id: int,
    *,
    username: str,
    recipient_count: int,
    frozen_html: str,
    frozen_text: str,
    slug: str,
) -> None:
    conn.execute(
        "UPDATE newsletter_issues SET status = 'sent', sent_at = now(), sent_by = %s, recipient_count = %s, "
        "rendered_html = %s, rendered_text = %s, updated_at = now() WHERE id = %s",
        (username, recipient_count, frozen_html, frozen_text, issue_id),
    )
    record_audit(
        username, "subscription.digest_sent", "newsletter_issues", str(issue_id),
        f"Queued digest '{slug}' for {counted(recipient_count, 'recipient')}", conn=conn,
    )


def parse_mailchimp_csv(raw: bytes) -> dict:
    """Parse a Mailchimp audience export CSV, keeping only valid, deduplicated subscribed emails."""
    rows = csv_utils.read_csv_upload(raw)
    if not rows:
        return {"emails": [], "invalid": 0, "skipped_status": 0}
    keys = set(rows[0].keys())
    email_col = "email address" if "email address" in keys else ("email" if "email" in keys else "")
    status_col = "status" if "status" in keys else ("email status" if "email status" in keys else "")
    if not email_col:
        raise ValueError("CSV must contain an 'Email Address' or 'Email' column.")

    emails: list[str] = []
    seen: set[str] = set()
    invalid = 0
    skipped_status = 0
    for row in rows:
        raw_email = (row.get(email_col) or "").strip()
        if not raw_email:
            continue
        if status_col:
            status_val = (row.get(status_col) or "").strip().lower()
            if status_val and status_val != "subscribed":
                skipped_status += 1
                continue
        try:
            clean = validate_optional_email(raw_email)
        except ValueError:
            invalid += 1
            continue
        if not clean:
            invalid += 1
            continue
        key = clean.lower()
        if key not in seen:
            seen.add(key)
            emails.append(clean)
    return {"emails": emails, "invalid": invalid, "skipped_status": skipped_status}


@router.get("/digests")
def list_digests(_: dict = Depends(require_admin)):
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT * FROM newsletter_issues ORDER BY window_start DESC, id DESC LIMIT 50"
        ).fetchall()
    return {"digests": [_issue_dict(r) for r in rows]}


@router.post("/digests/build", dependencies=[Depends(_not_in_demo("Creating weekly digest draft"))])
def build_digest(body: DigestBuildIn, user: dict = Depends(require_admin)):
    require_not_demo_mode("Creating weekly digest draft")
    if body.window_end < body.window_start:
        raise HTTPException(status_code=400, detail="window_end must be on or after window_start")
    label = _date_label(body.window_start, body.window_end)
    subtitle = body.subtitle.strip() or f"Weekly Announcements & Meetings \u00b7 {label}"
    subject = body.subject.strip() or f"City Announcements and Meetings for {label}"
    sections = section_dicts(body.sections) if body.sections is not None else _default_sections(body.note)
    with pool.connection() as conn, conn.transaction():
        slug = _make_slug(conn, body.window_start)
        row = returned_row(conn.execute(
            "INSERT INTO newsletter_issues (slug, topic, subject, subtitle, window_start, window_end, sections_json, created_by) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s) RETURNING *",
            (slug, body.topic.strip() or "announcements", subject, subtitle,
             body.window_start, body.window_end, json.dumps(sections), user["username"]),
        ))
        record_audit(
            user["username"], "subscription.digest_built", "newsletter_issues", str(row["id"]),
            f"Built digest draft '{slug}'", conn=conn,
        )
    return _issue_dict(row)


@router.put("/digests/{issue_id}")
def update_digest(issue_id: int, body: DigestUpdateIn, user: dict = Depends(require_admin)):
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
        sections = json.dumps(section_dicts(body.sections)) if body.sections is not None else json.dumps(row["sections_json"])
        updated = returned_row(conn.execute(
            "UPDATE newsletter_issues SET subject = %s, subtitle = %s, topic = %s, sections_json = %s::jsonb, "
            "updated_at = now() WHERE id = %s RETURNING *",
            (subject, subtitle, topic, sections, issue_id),
        ))
        record_audit(
            user["username"], "subscription.digest_updated", "newsletter_issues", str(issue_id),
            f"Updated digest draft '{updated['slug']}'", conn=conn,
        )
    return _issue_dict(updated)


@router.post("/digests/{issue_id}/test")
def test_digest(issue_id: int, user: dict = Depends(require_admin)):
    # audit-exempt: sends a test preview only to the signed-in admin without changing stored state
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
    issue = _issue_dict(row)
    archive = archive_url(base_url, issue)
    html_body = newsletter_digest_layout.render_digest_html(
        subject=issue["subject"], subtitle=issue["subtitle"], sections=issue["sections"],
        branding=branding, base_url=base_url, archive_url=archive,
    )
    text_body = newsletter_digest_layout.render_digest_text(
        subject=issue["subject"], subtitle=issue["subtitle"], sections=issue["sections"],
        archive_url=archive,
    )
    host, port, sender, password, username = smtp
    sender_name = " ".join(str(branding.get("city_title") or "").split())
    mail_server.send_smtp_mail(
        host, port, sender, password, [recipient], f"[TEST] {issue['subject']}", text_body,
        html_body=html_body, sender_name=sender_name, smtp_username=username,
    )
    return {"ok": True, "sent_to": recipient}


def _digest_recipient_count(conn: Conn, topic: str) -> int:
    if topic == "users":
        return len(subscriptions.active_user_emails(conn))
    if topic == "all":
        return int(returned_row(conn.execute(
            "SELECT count(DISTINCT email) AS n FROM public_subscriptions WHERE is_active = TRUE"
        ))["n"])
    return int(returned_row(conn.execute(
        "SELECT count(*) AS n FROM public_subscriptions WHERE topic = %s AND is_active = TRUE",
        (topic,),
    ))["n"])


def _digest_recipients(conn: Conn, topic: str) -> list[tuple[str, str]]:
    if topic == "users":
        return [(em, "") for em in subscriptions.active_user_emails(conn)]
    if topic == "all":
        rows = conn.execute(
            "SELECT DISTINCT ON (email) email, token FROM public_subscriptions "
            "WHERE is_active = TRUE ORDER BY email, id DESC"
        ).fetchall()
        return [(r["email"], r["token"]) for r in rows]
    rows = conn.execute(
        "SELECT email, token FROM public_subscriptions WHERE topic = %s AND is_active = TRUE ORDER BY id",
        (topic,),
    ).fetchall()
    return [(r["email"], r["token"]) for r in rows]


@router.post("/digests/{issue_id}/send")
def send_digest(issue_id: int, user: dict = Depends(require_admin)):
    require_not_demo_mode("Sending weekly digest")
    with pool.connection() as conn:
        preview = conn.execute("SELECT subject, topic, status FROM newsletter_issues WHERE id = %s", (issue_id,)).fetchone()
        if not preview:
            raise HTTPException(status_code=404, detail="Digest not found")
        if preview["status"] == "sent":
            raise HTTPException(status_code=400, detail="Digest has already been sent")
        recipient_count = _digest_recipient_count(conn, preview["topic"])
    who = "user" if preview["topic"] == "users" else "subscriber"
    ask_first(
        "digest",
        f'Send "{preview["subject"]}" to {counted(recipient_count, who)}?',
        because="A sent weekly digest cannot be recalled.",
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
        issue = _issue_dict(row)
        base_url = email_layout.resolve_email_base_url()
        archive = archive_url(base_url, issue)
        frozen_html = newsletter_digest_layout.render_digest_html(
            subject=issue["subject"], subtitle=issue["subtitle"], sections=issue["sections"],
            branding=branding, base_url=base_url, archive_url=archive,
        )
        frozen_text = newsletter_digest_layout.render_digest_text(
            subject=issue["subject"], subtitle=issue["subtitle"], sections=issue["sections"],
            archive_url=archive,
        )
        subs = _digest_recipients(conn, issue["topic"])
        for sub_email, sub_token in subs:
            unsub_url = subscriptions._unsubscribe_url(base_url, sub_token) if sub_token else ""
            prefs_url = f"{base_url}/subscriptions" if sub_token else ""
            sub_html = newsletter_digest_layout.render_digest_html(
                subject=issue["subject"], subtitle=issue["subtitle"], sections=issue["sections"],
                branding=branding, base_url=base_url, archive_url=archive,
                unsubscribe_url=unsub_url, prefs_url=prefs_url,
            )
            sub_text = newsletter_digest_layout.render_digest_text(
                subject=issue["subject"], subtitle=issue["subtitle"], sections=issue["sections"],
                archive_url=archive, unsubscribe_url=unsub_url,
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
            )
        conn.execute(
            "UPDATE newsletter_issues SET status = 'sent', sent_at = now(), sent_by = %s, recipient_count = %s, "
            "rendered_html = %s, rendered_text = %s, updated_at = now() WHERE id = %s",
            (user["username"], len(subs), frozen_html, frozen_text, issue_id),
        )
        record_audit(
            user["username"], "subscription.digest_sent", "newsletter_issues", str(issue_id),
            f"Queued digest '{issue['slug']}' for {counted(len(subs), who)}", conn=conn,
        )
    return {"ok": True, "slug": issue["slug"], "recipient_count": len(subs)}


@public_router.get("/bulletins/{slug}", response_class=HTMLResponse)
def view_digest_archive(slug: str):
    if not _SLUG_RE.match(slug):
        raise HTTPException(status_code=404, detail="Bulletin not found")
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT rendered_html, topic FROM newsletter_issues WHERE slug = %s AND status = 'sent'",
            (slug,),
        ).fetchone()
    if not row or not row["rendered_html"] or not archive_is_public(row["topic"]):
        raise HTTPException(status_code=404, detail="Bulletin not found")
    return HTMLResponse(content=row["rendered_html"])


IMPORT_CONSENT_NEEDED = (
    "Confirm that everyone in the file agreed to get these emails. "
    "Imported addresses are not sent a confirmation email."
)


def _import_subscribers(parsed: dict, clean_topic: str, *, dry_run: bool, username: str) -> dict:
    with pool.connection() as conn, conn.transaction():
        to_add, already = subscriptions.import_subscribers(
            conn, clean_topic, parsed["emails"], dry_run=dry_run, username=username,
        )
    return {
        "dry_run": dry_run,
        "topic": clean_topic,
        "valid": len(parsed["emails"]),
        "new": to_add,
        "already_subscribed": already,
        "skipped_status": parsed["skipped_status"],
        "invalid": parsed["invalid"],
    }


@router.post("/import-csv")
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
            raise HTTPException(status_code=400, detail=IMPORT_CONSENT_NEEDED)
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
        parsed = parse_mailchimp_csv(raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    clean_topic = topic.strip() or "announcements"
    # audit-exempt: delegates to subscriptions.import_subscribers which calls record_audit() on non-dry-run imports
    return await run_in_threadpool(_import_subscribers, parsed, clean_topic, dry_run=dry_run, username=user["username"])
