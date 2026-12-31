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

"""Adding, changing and removing a notice."""
from __future__ import annotations

from datetime import datetime

from fastapi import HTTPException

from ....values.web_addresses import web_address
from ....subscriptions.announcements import STILL_PUBLIC
from ....saving.ask_first import ask_to_delete, goes_too
from . import queries
from .attachments import ALT_REQUIRED, is_picture, uploaded_url
from .listings import shown_notice
from .models import NoticeIn, NoticePatch
from .publishing import announce, ask_to_publish
from ....registry.file_use import remove_unused_files
from ....audit import record_audit
from ....auth.config import require_not_demo_mode
from ....values.civic_time import require_day_on_show
from ....values.dates import parse_optional_date, parse_optional_timestamp
from ....db import pool
from .categories import require_notice_category
from ....pdf.ua import is_placeholder_alt
from ....pdf_accessibility.companions import forget_originals, mark_companion_stale_if_changed
from ....db.rows import Conn, Row, require_row
from ....saving.writes import NOW

_TEXTS = ("title", "summary", "body", "department", "contact_info")


def _publish_time(text: str | None) -> datetime | None:
    return parse_optional_timestamp(text, "publish_at must be an ISO-8601 date/time")


def _now_or_later(conn: Conn, typed: datetime | None, stored: datetime | None = None) -> tuple[bool, datetime]:
    """Whether publishing it makes it public now, and its date. A date in the future that staff send with it makes it
    wait, as for a blog post. Without one it is public at once, whatever date it had."""
    # The server's own clock can be a little ahead, and the notice would then wait for the database to catch up.
    now = queries.moment(conn)
    when = typed or min(stored or now, now)
    return when <= now, when


def _goes_public(prev: Row, row: Row) -> bool:
    """Whether this change publishes a notice or schedules it, or adds an email to what staff scheduled."""
    if row["is_published"] or prev["is_published"]:
        return row["is_published"] and not prev["is_published"]
    adds_email = row["notify_subscribers"] and not prev["notify_subscribers"]
    return row["scheduled_publish_at"] is not None and (prev["scheduled_publish_at"] is None or adds_email)


def add_notice(body: NoticeIn, user: dict) -> dict:
    """Add a notice, and tell subscribers if it is published."""
    title = body.title
    require_not_demo_mode("Creating notices")
    require_notice_category(body.category)
    expires, deadline = parse_optional_date(body.expires_at, field="expires_at"), parse_optional_date(body.deadline_at, field="deadline_at")
    publish_at, is_published = _publish_time(body.publish_at), body.is_published
    with pool.connection() as conn, conn.transaction():
        if is_published:
            is_published, publish_at = _now_or_later(conn, publish_at)
        values = {
            **{field: getattr(body, field).strip() for field in _TEXTS},
            "category": body.category,
            "attachment_url": web_address(body.attachment_url, "attachment_url", or_page=True),
            "attachment_alt": body.attachment_alt.strip(),
            "publish_at": publish_at or NOW,
            "scheduled_publish_at": None if is_published else publish_at,
            "expires_at": expires,
            "deadline_at": deadline,
            "is_pinned": body.is_pinned,
            "is_published": is_published,
            "notify_subscribers": body.notify_subscribers,
            "created_by": user["username"],
        }
        if publish_at:
            require_day_on_show(conn, publish_at, expires)
        row = queries.insert_notice(conn, values)
        if publish_at:
            ask_to_publish(conn, row)
        if is_published:
            announce(conn, row, "A new", actor=user["username"])
        record_audit(user["username"], "notice.create", "city_notices", str(row["id"]), f"[{body.category}] {title}", conn=conn)
    return shown_notice(row)


def _sent_changes(body: NoticePatch) -> dict:
    """The columns to write for what was sent. Blank text clears the last day and the deadline, but not the start."""
    changes: dict = {field: value.strip() for field in _TEXTS if (value := getattr(body, field)) is not None}
    for field in ("expires_at", "deadline_at"):
        if getattr(body, field) is not None:
            changes[field] = parse_optional_date(getattr(body, field), field=field)
    publish_at = _publish_time(body.publish_at)
    if publish_at is not None:
        changes["publish_at"] = publish_at
    for field in ("category", "is_pinned", "is_published", "notify_subscribers"):
        if getattr(body, field) is not None:
            changes[field] = getattr(body, field)
    return changes


def _publishing_changes(conn: Conn, prev: Row, body: NoticePatch, publish_at: datetime | None) -> dict:
    """Publishing it, or a new date for one that is published, by the one rule for both. Nothing otherwise."""
    published = prev["is_published"] if body.is_published is None else body.is_published
    if not published or (prev["is_published"] and publish_at is None):
        return {}
    public_now, when = _now_or_later(conn, publish_at, prev["publish_at"])
    return {"is_published": public_now, "publish_at": when, "scheduled_publish_at": None if public_now else when}


def _next_schedule(prev: Row, body: NoticePatch, publish_at: datetime | None) -> datetime | None:
    """When the scheduler should publish it. Publishing, a blank date and taking it down all cancel the schedule."""
    published = prev["is_published"] if body.is_published is None else body.is_published
    if published or (body.publish_at is not None and not body.publish_at.strip()):
        return None
    if publish_at is not None:
        return publish_at
    return None if body.is_published is False else prev["scheduled_publish_at"]


def _require_picture_described(prev: Row, body: NoticePatch, schedule: datetime | None) -> None:
    """Checked when staff publish or schedule, not by the scheduler: a legal notice must still post on time."""
    publishing = bool(body.is_published) and not prev["is_published"]
    scheduling = schedule is not None and schedule != prev["scheduled_publish_at"]
    description = prev["attachment_alt"] if body.attachment_alt is None else body.attachment_alt
    if (publishing or scheduling) and prev["attachment_key"] and is_picture(prev["attachment_filename"]) and is_placeholder_alt(description):
        raise HTTPException(status_code=400, detail=ALT_REQUIRED)


def _attachment_changes(body: NoticePatch, new_url: str | None, *, drop_file: bool) -> dict:
    changes = {} if new_url is None else {"attachment_url": new_url}
    if drop_file:
        return {**changes, "attachment_key": "", "attachment_filename": "", "attachment_alt": "", "attachment_size_bytes": 0}
    if body.attachment_alt is not None:
        changes["attachment_alt"] = body.attachment_alt.strip()
    return changes


def _check_last_day(conn: Conn, prev: Row, row: Row, changes: dict) -> None:
    """Checked when staff publish, schedule or change a date, so that an old post can still have its text corrected."""
    schedule = changes["scheduled_publish_at"]
    if row["is_published"] and not prev["is_published"]:
        require_day_on_show(conn, changes.get("publish_at"), row["expires_at"])
    elif {"publish_at", "expires_at"} & changes.keys() and (row["is_published"] or schedule):
        require_day_on_show(conn, schedule or row["publish_at"], row["expires_at"])


def edit_notice(notice_id: int, body: NoticePatch, user: dict) -> dict:
    """Change a notice. A file it replaces is removed once the change is saved."""
    require_not_demo_mode("Updating notices")
    if body.category is not None:
        require_notice_category(body.category)
    changes = _sent_changes(body)
    with pool.connection() as conn, conn.transaction():
        prev = queries.lock_notice(conn, notice_id)
        if not prev:
            raise HTTPException(status_code=404, detail="Notice not found")
        new_url = web_address(body.attachment_url, "attachment_url", or_page=True) if body.attachment_url is not None else None
        drop_file = bool(prev["attachment_key"]) and new_url is not None and new_url != uploaded_url(notice_id)
        now_or_later = _publishing_changes(conn, prev, body, changes.get("publish_at"))
        schedule = now_or_later.get("scheduled_publish_at") or _next_schedule(prev, body, changes.get("publish_at"))
        if not drop_file:
            _require_picture_described(prev, body, schedule)
        changes |= {"scheduled_publish_at": schedule, **_attachment_changes(body, new_url, drop_file=drop_file), **now_or_later}
        row = require_row(queries.update_notice(conn, notice_id, changes))
        _check_last_day(conn, prev, row, changes)  # raising rolls the change back
        if _goes_public(prev, row):
            ask_to_publish(conn, row)
        if drop_file:
            ask_to_delete(f"the file {prev['attachment_filename']}")
            mark_companion_stale_if_changed(conn, "notice", notice_id, "removed")
            originals = forget_originals(conn, "notice", [notice_id])
        if row["is_published"] and not prev["is_published"]:
            announce(conn, row, "A", actor=user["username"])
        record_audit(user["username"], "notice.update", "city_notices", notice_id, f"Updated notice #{notice_id}", conn=conn)
    if drop_file:
        remove_unused_files([prev["attachment_key"], *originals])
    return shown_notice(row)


def remove_notice(notice_id: int, actor: str) -> str:
    """Remove a notice with its attachment. Returns its title."""
    with pool.connection() as conn:
        answers = queries.count_responses(conn, notice_id)
        row = queries.delete_notice(conn, notice_id)
        if not row:
            raise HTTPException(status_code=404, detail="Notice not found")
        ask_to_delete(f"“{row['title']}”", because=[STILL_PUBLIC if row["is_public_now"] else "", goes_too((answers, "response"))])
        originals = forget_originals(conn, "notice", [notice_id])
        record_audit(actor, "notice.delete", "city_notices", notice_id, f"Deleted notice #{notice_id}: {row['title']}", conn=conn)
    remove_unused_files([row["attachment_key"], *originals])
    return row["title"]
