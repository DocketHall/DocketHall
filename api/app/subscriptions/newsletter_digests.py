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

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field

from .. import subscriptions
from ..messages import email_layout
from . import newsletter_digest_layout
from ..values import dates
from ..audit import record_audit
from ..auth.config import require_not_demo_mode
from ..db import pool
from ..limits.public_limits import enforce_visitor_limit, within_limit
from ..db.rows import Conn, returned_row
from ..site_settings.queries import load_site_settings
from ..text.words import counted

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
_SENDS_PER_PERSON = 5
_TESTS_PER_PERSON = 10
_SEND_WINDOW_SECONDS = 600
_ARCHIVE_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; img-src 'self' https: http:; style-src 'unsafe-inline'; "
        "base-uri 'none'; frame-ancestors 'self'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Cache-Control": "public, max-age=60",
    "Vary": "Host",
}


def count_digest_send(user: dict) -> None:
    """Limit each person to five newsletter/digest sends in ten minutes (counted after confirming)."""
    if not within_limit("newsletter_send", f"user:{user['username']}", _SENDS_PER_PERSON, _SEND_WINDOW_SECONDS):
        raise HTTPException(
            status_code=429,
            detail="You have sent several emails in the last few minutes. Please wait a while and try again.",
        )


def count_digest_test(user: dict) -> None:
    """Limit each person to ten test preview emails in ten minutes."""
    if not within_limit("newsletter_test", f"user:{user['username']}", _TESTS_PER_PERSON, _SEND_WINDOW_SECONDS):
        raise HTTPException(
            status_code=429,
            detail="You have sent several test emails in the last few minutes. Please wait a while and try again.",
        )

# Audiences that are DocketHall accounts or staff, not people who signed up for a mailing list.
GROUP_PREFIXES = ("role:", "board:", "dept:")


def is_group_audience(audience_id: str) -> bool:
    return audience_id == "users" or audience_id.startswith(GROUP_PREFIXES)


def archive_is_public(topic: str) -> bool:
    """Whether a sent digest gets a public archive page: not when it went only to DocketHall groups."""
    audiences = [part.strip() for part in (topic or "all").split(",") if part.strip()]
    return any(not is_group_audience(a) for a in audiences)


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


def section_dicts(sections: list[DigestSectionIn]) -> list[dict]:
    """Sections as they are stored."""
    return [section.model_dump() for section in sections]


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


@public_router.get("/bulletins/{slug}", response_class=HTMLResponse)
def view_digest_archive(slug: str, request: Request):
    enforce_visitor_limit(request, "digest_archive", 60, 60)
    if not _SLUG_RE.match(slug):
        raise HTTPException(status_code=404, detail="Bulletin not found")
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT * FROM newsletter_issues WHERE slug = %s AND status = 'sent'",
            (slug,),
        ).fetchone()
        branding = load_site_settings(conn) if row else {}
    if not row or not row["rendered_html"] or not archive_is_public(row["topic"]):
        raise HTTPException(status_code=404, detail="Bulletin not found")
    # Re-render from structured sections so restored/tampered rendered_html can never execute scripts.
    issue = _issue_dict(row)
    safe_html = newsletter_digest_layout.render_digest_html(
        subject=issue["subject"], subtitle=issue["subtitle"], sections=issue["sections"],
        branding=branding, base_url=email_layout.resolve_email_base_url(),
    )
    return HTMLResponse(content=safe_html, headers=_ARCHIVE_HEADERS)


IMPORT_CONSENT_NEEDED = (
    "Confirm that everyone in the file agreed to get these emails. "
    "Imported addresses are not sent a confirmation email."
)


def import_subscribers(parsed: dict, clean_topic: str, *, dry_run: bool, username: str) -> dict:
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
