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

"""Weekly city digest builder, public archive, and Mailchimp subscriber CSV import."""
from __future__ import annotations

import csv
from datetime import date
import io
import json
import re
import secrets

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from . import email_layout, mail_server, outbox, subscriptions
from .audit import record_audit
from .auth.config import require_not_demo_mode
from .auth.sessions import require_admin
from .db import pool
from .email_addresses import validate_optional_email
from .rows import Conn, returned_row
from .site_settings.queries import load_site_settings

router = APIRouter(prefix="/api/subscriptions", tags=["subscriptions"])
public_router = APIRouter(tags=["subscriptions"])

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
_MAX_IMPORT_BYTES = 5 * 1024 * 1024


class DigestBuildIn(BaseModel):
    window_start: date
    window_end: date
    topic: str = Field(default="announcements", max_length=64)
    subject: str = Field(default="", max_length=200)
    subtitle: str = Field(default="", max_length=200)
    note: str = Field(default="", max_length=4000)


class DigestUpdateIn(BaseModel):
    subject: str | None = Field(default=None, max_length=200)
    subtitle: str | None = Field(default=None, max_length=200)
    topic: str | None = Field(default=None, max_length=64)
    sections: list[dict] | None = Field(default=None, max_length=20)


def _table_exists(conn: Conn, name: str) -> bool:
    row = conn.execute("SELECT to_regclass(%s) IS NOT NULL AS found", (name,)).fetchone()
    return bool(row and row["found"])


def _safe_date_label(start: date, end: date) -> str:
    if start.year == end.year and start.month == end.month:
        return f"{start.strftime('%b')} {start.day}\u2013{end.day}, {end.year}"
    return f"{start.strftime('%b')} {start.day} \u2013 {end.strftime('%b')} {end.day}, {end.year}"


def _build_sections(conn: Conn, window_start: date, window_end: date, note: str = "") -> list[dict]:
    """Pull published announcements, events, and meetings for the date window (skipping disabled modules)."""
    sections: list[dict] = []

    if _table_exists(conn, "notices"):
        rows = conn.execute(
            "SELECT title, COALESCE(summary, body, '') AS body FROM notices "
            "WHERE is_published = TRUE AND created_at::date BETWEEN %s AND %s "
            "ORDER BY created_at DESC LIMIT 20",
            (window_start, window_end),
        ).fetchall()
        if rows:
            sections.append({
                "kind": "announcements",
                "heading": "Announcements",
                "items": [{"title": str(r["title"] or ""), "body": str(r["body"] or "")[:800]} for r in rows],
            })

    if _table_exists(conn, "calendar_events"):
        rows = conn.execute(
            "SELECT title, starts_at, location, COALESCE(description, '') AS body FROM calendar_events "
            "WHERE starts_at::date BETWEEN %s AND %s "
            "ORDER BY starts_at ASC LIMIT 20",
            (window_start, window_end),
        ).fetchall()
        if rows:
            sections.append({
                "kind": "events",
                "heading": "Events",
                "items": [
                    {
                        "title": str(r["title"] or ""),
                        "when": r["starts_at"].strftime("%A, %B %-d — %-I:%M %p") if r["starts_at"] else "",
                        "location": str(r["location"] or ""),
                        "body": str(r["body"] or "")[:800],
                    }
                    for r in rows
                ],
            })

    if _table_exists(conn, "agendas"):
        rows = conn.execute(
            "SELECT title, meeting_date, status FROM agendas "
            "WHERE meeting_date BETWEEN %s AND %s "
            "ORDER BY meeting_date ASC LIMIT 20",
            (window_start, window_end),
        ).fetchall()
        if rows:
            items = []
            for r in rows:
                st = str(r["status"] or "").lower()
                badge = "cancelled" if "cancel" in st else ("rescheduled" if "resched" in st else "")
                items.append({
                    "when": r["meeting_date"].strftime("%B %-d") if r["meeting_date"] else "",
                    "title": str(r["title"] or ""),
                    "status": badge,
                    "body": "",
                })
            sections.append({"kind": "meetings", "heading": "Meetings at City Hall — All are welcome", "items": items})

    if note.strip():
        sections.append({"kind": "note", "heading": "Did You Know?", "items": [{"body": note.strip()}]})
    return sections


def _make_slug(conn: Conn, window_start: date) -> str:
    base = window_start.strftime("%Y-%m-%d")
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
        "sent_at": row["sent_at"].isoformat() if row["sent_at"] else None,
        "recipient_count": int(row["recipient_count"] or 0),
        "created_by": row["created_by"],
        "sent_by": row["sent_by"],
        "created_at": row["created_at"].isoformat() if row["created_at"] else "",
    }


def parse_mailchimp_csv(raw_text: str) -> dict:
    """Parse a Mailchimp audience export CSV, keeping only valid, deduplicated subscribed emails."""
    reader = csv.DictReader(io.StringIO(raw_text.lstrip("\ufeff")))
    fieldnames = {f.strip().lower(): f for f in (reader.fieldnames or []) if f}
    email_col = fieldnames.get("email address") or fieldnames.get("email") or ""
    status_col = fieldnames.get("status") or fieldnames.get("email status") or ""
    if not email_col:
        raise ValueError("CSV must contain an 'Email Address' or 'Email' column.")

    emails: list[str] = []
    seen: set[str] = set()
    invalid = 0
    skipped_status = 0
    for row in reader:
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
    return {
        "emails": emails,
        "invalid": invalid,
        "skipped_status": skipped_status,
    }


@router.get("/digests")
def list_digests(_: dict = Depends(require_admin)):
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT * FROM newsletter_issues ORDER BY window_start DESC, id DESC LIMIT 50"
        ).fetchall()
    return {"digests": [_issue_dict(r) for r in rows]}


@router.post("/digests/build")
def build_digest(body: DigestBuildIn, user: dict = Depends(require_admin)):
    if body.window_end < body.window_start:
        raise HTTPException(status_code=400, detail="window_end must be on or after window_start")
    subtitle = body.subtitle.strip() or f"Weekly Announcements & Meetings \u00b7 {_safe_date_label(body.window_start, body.window_end)}"
    subject = body.subject.strip() or f"Village Announcements and Meetings for {_safe_date_label(body.window_start, body.window_end)}"
    with pool.connection() as conn, conn.transaction():
        sections = _build_sections(conn, body.window_start, body.window_end, note=body.note)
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
    archive_url = f"{base_url}/bulletins/{issue['slug']}"
    html_body = email_layout.render_digest_html(
        subject=issue["subject"], subtitle=issue["subtitle"], sections=issue["sections"],
        branding=branding, base_url=base_url, archive_url=archive_url,
    )
    text_body = email_layout.render_digest_text(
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
def send_digest(issue_id: int, user: dict = Depends(require_admin)):
    require_not_demo_mode("Sending weekly digest")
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
        archive_url = f"{base_url}/bulletins/{issue['slug']}"
        frozen_html = email_layout.render_digest_html(
            subject=issue["subject"], subtitle=issue["subtitle"], sections=issue["sections"],
            branding=branding, base_url=base_url, archive_url=archive_url,
        )
        frozen_text = email_layout.render_digest_text(
            subject=issue["subject"], subtitle=issue["subtitle"], sections=issue["sections"],
            archive_url=archive_url,
        )
        subs = conn.execute(
            "SELECT email, token FROM public_subscriptions WHERE topic = %s AND is_active = TRUE ORDER BY id",
            (issue["topic"],),
        ).fetchall()
        for sub in subs:
            unsub_url = subscriptions._unsubscribe_url(base_url, sub["token"])
            prefs_url = f"{base_url}/subscriptions"
            sub_html = email_layout.render_digest_html(
                subject=issue["subject"], subtitle=issue["subtitle"], sections=issue["sections"],
                branding=branding, base_url=base_url, archive_url=archive_url,
                unsubscribe_url=unsub_url, prefs_url=prefs_url,
            )
            sub_text = email_layout.render_digest_text(
                subject=issue["subject"], subtitle=issue["subtitle"], sections=issue["sections"],
                archive_url=archive_url, unsubscribe_url=unsub_url,
            )
            outbox.enqueue(
                conn,
                "email",
                {
                    "to": [sub["email"]],
                    "subject": issue["subject"],
                    "body": sub_text,
                    "html_body": sub_html,
                    "headers": subscriptions._one_click_headers(base_url, sub["token"]),
                    "subscription_token": sub["token"],
                },
                label="newsletter_digest",
                recipient=sub["email"],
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
            f"Queued digest '{issue['slug']}' for {len(subs)} subscriber(s)", conn=conn,
        )
    return {"ok": True, "slug": issue["slug"], "recipient_count": len(subs)}


@public_router.get("/bulletins/{slug}", response_class=HTMLResponse)
def view_digest_archive(slug: str):
    if not _SLUG_RE.match(slug):
        raise HTTPException(status_code=404, detail="Bulletin not found")
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT rendered_html FROM newsletter_issues WHERE slug = %s AND status = 'sent'",
            (slug,),
        ).fetchone()
    if not row or not row["rendered_html"]:
        raise HTTPException(status_code=404, detail="Bulletin not found")
    return HTMLResponse(content=row["rendered_html"])


def _import_subscribers(parsed: dict, clean_topic: str, *, dry_run: bool, username: str) -> dict:
    with pool.connection() as conn, conn.transaction():
        existing = {
            r["email"].strip().lower()
            for r in conn.execute(
                "SELECT email FROM public_subscriptions WHERE topic = %s",
                (clean_topic,),
            ).fetchall()
        }
        to_add = [em for em in parsed["emails"] if em.lower() not in existing]
        already = len(parsed["emails"]) - len(to_add)
        if not dry_run and to_add:
            for em in to_add:
                conn.execute(
                    "INSERT INTO public_subscriptions (email, topic, token, is_active) "
                    "VALUES (%s, %s, %s, TRUE) ON CONFLICT (email, topic) DO NOTHING",
                    (em, clean_topic, secrets.token_urlsafe(24)),
                )
            record_audit(
                username, "subscription.csv_imported", "public_subscriptions", clean_topic,
                f"Imported {len(to_add)} subscriber(s) to '{clean_topic}'", conn=conn,
            )
    return {
        "dry_run": dry_run,
        "topic": clean_topic,
        "valid": len(parsed["emails"]),
        "new": len(to_add),
        "already_subscribed": already,
        "skipped_status": parsed["skipped_status"],
        "invalid": parsed["invalid"],
    }


@router.post("/import-csv")
async def import_mailchimp_csv(
    file: UploadFile = File(...),
    topic: str = Form("announcements", max_length=64),
    dry_run: bool = Form(True),
    user: dict = Depends(require_admin),
):
    require_not_demo_mode("Importing subscribers")
    raw = await file.read(_MAX_IMPORT_BYTES + 1)
    if len(raw) > _MAX_IMPORT_BYTES:
        raise HTTPException(status_code=400, detail="CSV file must be 5 MB or smaller")
    try:
        parsed = parse_mailchimp_csv(raw.decode("utf-8", errors="replace"))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    clean_topic = topic.strip() or "announcements"
    # audit-exempt: delegates to _import_subscribers which calls record_audit() on non-dry-run imports
    return await run_in_threadpool(_import_subscribers, parsed, clean_topic, dry_run=dry_run, username=user["username"])
