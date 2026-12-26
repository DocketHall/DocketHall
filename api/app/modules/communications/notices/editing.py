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

from datetime import date, datetime

from fastapi import HTTPException

from . import queries
from .attachments import ALT_REQUIRED, is_picture, uploaded_url
from .listings import shown_notice
from .models import NoticeIn, NoticePatch
from .publishing import announce, require_confirmed
from ....audit import record_audit
from ....auth.config import require_not_demo_mode
from ....civic_time import city_timezone, city_today
from ....dates import parse_optional_date, parse_optional_timestamp
from ....db import pool
from ....field_errors import field_error
from .categories import require_notice_category
from ....pdf.ua import is_placeholder_alt
from ....pdf_accessibility.companions import forget_originals, mark_companion_stale_if_changed
from ....rows import Conn, Row, require_row
from ....storage import remove_storage_objects
from ....writes import NOW

_TEXTS = ("title", "summary", "body", "department", "contact_info")


def _checked_attachment_url(url: str) -> str:
    raw_str = url or ""
    if any(ord(c) < 32 or c == "\x7f" for c in raw_str) or "\\" in raw_str or "%5c" in raw_str.lower():
        raise HTTPException(status_code=400, detail="Attachment URL contains invalid characters")
    clean = raw_str.strip()
    if not clean:
        return ""
    if clean.startswith("/") and not clean.startswith("//"):
        return clean
    if clean.lower().startswith(("http://", "https://")):
        return clean
    raise HTTPException(status_code=400, detail="Attachment URL must start with https://, http://, or /")


def _publish_time(text: str | None) -> datetime | None:
    return parse_optional_timestamp(text, "publish_at must be an ISO-8601 date/time")


def _require_a_day_on_show(conn: Conn, last_day: date | None, starts: datetime | None) -> None:
    """Refuse a last day that hides the notice before anyone could read it. Without `starts` it goes out now."""
    first_day = starts.astimezone(city_timezone(conn)).date() if starts else city_today(conn)
    if last_day and last_day < first_day:
        raise field_error("The day to hide the post is before it is published.", "expires_at")


def _starts_sending(prev: Row | None, row: Row, *, scheduled: bool) -> bool:
    """Whether this change emails subscribers, or schedules it for later."""
    if not row["notify_subscribers"] or (prev and prev["is_published"]):
        return False
    if row["is_published"]:
        return True
    return scheduled and not (prev and prev["scheduled_publish_at"] and prev["notify_subscribers"])


def add_notice(body: NoticeIn, user: dict) -> dict:
    """Add a notice, and tell subscribers if it is published."""
    title = body.title.strip()
    require_not_demo_mode("Creating notices")
    require_notice_category(body.category)
    if not title:
        raise HTTPException(status_code=400, detail="Title is required")
    expires, deadline = parse_optional_date(body.expires_at), parse_optional_date(body.deadline_at)
    publish_at = _publish_time(body.publish_at)
    values = {
        **{field: getattr(body, field).strip() for field in _TEXTS},
        "category": body.category,
        "attachment_url": _checked_attachment_url(body.attachment_url),
        "attachment_alt": body.attachment_alt.strip(),
        "publish_at": publish_at or NOW,
        "scheduled_publish_at": None if body.is_published else publish_at,
        "expires_at": expires,
        "deadline_at": deadline,
        "is_pinned": body.is_pinned,
        "is_published": body.is_published,
        "notify_subscribers": body.notify_subscribers,
        "created_by": user["username"],
    }
    with pool.connection() as conn, conn.transaction():
        if body.is_published or publish_at:
            _require_a_day_on_show(conn, expires, publish_at)
        row = queries.insert_notice(conn, values)
        if _starts_sending(None, row, scheduled=publish_at is not None):
            require_confirmed(conn, body.confirmed_recipients)
        if body.is_published:
            announce(conn, row, "A new", not_to=user.get("email", ""))
    record_audit(user["username"], "notice.create", "city_notices", str(row["id"]), f"[{body.category}] {title}")
    return shown_notice(row)


def _sent_changes(body: NoticePatch) -> dict:
    """The columns to write for what was sent. Blank text clears the last day and the deadline, but not the start."""
    changes: dict = {field: value.strip() for field in _TEXTS if (value := getattr(body, field)) is not None}
    for field in ("expires_at", "deadline_at"):
        if getattr(body, field) is not None:
            changes[field] = parse_optional_date(getattr(body, field))
    publish_at = _publish_time(body.publish_at)
    if publish_at is not None:
        changes["publish_at"] = publish_at
    for field in ("category", "is_pinned", "is_published", "notify_subscribers"):
        if getattr(body, field) is not None:
            changes[field] = getattr(body, field)
    return changes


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
        _require_a_day_on_show(conn, row["expires_at"], changes.get("publish_at"))
    elif {"publish_at", "expires_at"} & changes.keys() and (row["is_published"] or schedule):
        _require_a_day_on_show(conn, row["expires_at"], schedule or row["publish_at"])


def edit_notice(notice_id: int, body: NoticePatch, user: dict) -> dict:
    """Change a notice. A file it replaces is removed once the change is saved."""
    require_not_demo_mode("Updating notices")
    if body.category is not None:
        require_notice_category(body.category)
    if body.title is not None and not body.title.strip():
        raise HTTPException(status_code=400, detail="Title is required")
    changes = _sent_changes(body)
    with pool.connection() as conn, conn.transaction():
        prev = queries.lock_notice(conn, notice_id)
        if not prev:
            raise HTTPException(status_code=404, detail="Notice not found")
        new_url = _checked_attachment_url(body.attachment_url) if body.attachment_url is not None else None
        drop_file = bool(prev["attachment_key"]) and new_url is not None and new_url != uploaded_url(notice_id)
        schedule = _next_schedule(prev, body, changes.get("publish_at"))
        if not drop_file:
            _require_picture_described(prev, body, schedule)
        changes |= {"scheduled_publish_at": schedule, **_attachment_changes(body, new_url, drop_file=drop_file)}
        row = require_row(queries.update_notice(conn, notice_id, changes))
        _check_last_day(conn, prev, row, changes)  # raising rolls the change back
        if _starts_sending(prev, row, scheduled=schedule is not None):
            require_confirmed(conn, body.confirmed_recipients)
        if drop_file:
            mark_companion_stale_if_changed(conn, "notice", notice_id, "removed")
            originals = forget_originals(conn, "notice", [notice_id])
        if row["is_published"] and not prev["is_published"]:
            announce(conn, row, "A", not_to=user.get("email", ""))
    if drop_file:
        remove_storage_objects([prev["attachment_key"], *originals])
    record_audit(user["username"], "notice.update", "city_notices", str(notice_id), f"Updated notice #{notice_id}")
    return shown_notice(row)


def remove_notice(notice_id: int) -> str:
    """Remove a notice with its attachment. Returns its title."""
    with pool.connection() as conn:
        row = queries.delete_notice(conn, notice_id)
        if not row:
            raise HTTPException(status_code=404, detail="Notice not found")
        originals = forget_originals(conn, "notice", [notice_id])
    remove_storage_objects([row["attachment_key"], *originals])
    return row["title"]
