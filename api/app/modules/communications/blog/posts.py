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

"""Blog posts for staff: listing, adding, changing and removing them."""
from __future__ import annotations

from datetime import date, datetime, UTC

from fastapi import HTTPException, Request, Response
from psycopg.types.json import Jsonb

from . import queries
from .helpers import PostIn, PostPatch, parse_expires_at, parse_publish_at, row_to_post
from .publishing import announce
from .rules import normalize_tags, post_included_in_rss
from ....audit import record_audit
from ....auth.config import require_not_demo_mode
from ....civic_time import city_timezone
from ....db import pool
from ....field_errors import field_error
from ....paging import cut_page
from ....rows import Conn
from ....storage import remove_storage_objects


def page_of(response: Response, *, category_id: int | None, status: str, search: str, limit: int, offset: int) -> list[dict]:
    with pool.connection() as conn:
        rows = queries.posts_page(
            conn, category_id=category_id, search=search, status=status, limit=limit + 1, offset=offset,
        )
    return [row_to_post(r) for r in cut_page(response, rows, limit, offset)]


def _rss_policy(conn: Conn, category_id: int) -> str:
    policy = queries.category_rss_policy(conn, category_id)
    if policy is None:
        raise HTTPException(status_code=404, detail="Selected blog category not found")
    return policy


def _check_dates(conn: Conn, publish_at: datetime | None, expires_at: date | None) -> None:
    if publish_at and expires_at and expires_at < publish_at.astimezone(city_timezone(conn)).date():
        raise field_error("The stop date is before the post is published.", "expires_at")


def add_post(body: PostIn, user: dict, *, request: Request | None = None) -> dict:
    """Add a blog post, and announce it if it is out now."""
    require_not_demo_mode("Creating blog posts")
    title = body.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Post title is required")
    now = datetime.now(UTC)
    publish_at = parse_publish_at(body.publish_at) or now
    pending = ""
    if body.is_published and publish_at > now:
        pending = "subscribers" if body.notify_subscribers else "staff"
    values = {
        "category_id": body.category_id,
        "title": title,
        "lead_in": body.lead_in.strip(),
        "body": body.body.strip(),
        "tags": Jsonb(normalize_tags(body.tags)),
        "author_name": body.author_name.strip(),
        "is_featured": body.is_featured,
        "is_published": body.is_published,
        "publish_at": publish_at,
        "expires_at": parse_expires_at(body.expires_at),
        "comment_policy_override": body.comment_policy_override,
        "created_by": user["username"],
        "pending_announcement": pending,
        "image_alt": body.image_alt.strip(),
        "image_decorative": body.image_decorative,
    }
    with pool.connection() as conn, conn.transaction():
        if body.publish_at:  # a stop date in the past alone files an old post away
            _check_dates(conn, publish_at, values["expires_at"])
        values["include_in_rss"] = post_included_in_rss(_rss_policy(conn, body.category_id), body.include_in_rss)
        values["slug"] = queries.unique_slug(conn, "blog_posts", body.slug or title, "post")
        post = row_to_post(queries.post(conn, queries.insert_post(conn, values)))
        announce(conn, post, send_subscribers=body.notify_subscribers, request=request, not_to=user.get("email", ""))
    record_audit(user["username"], "blog.post_create", "blog_posts", str(post["id"]), f"Created blog post '{title}' ({post['computed_status']})")
    return post


def _sent_changes(body: PostPatch) -> dict:
    """The columns to write for what was sent, apart from the RSS choice, which depends on the category."""
    changes: dict = {}
    for field in ("category_id", "title", "lead_in", "body", "author_name", "is_featured", "is_published",
                  "comment_policy_override", "image_alt", "image_decorative"):
        value = getattr(body, field)
        if value is not None:
            changes[field] = value.strip() if isinstance(value, str) else value
    if body.tags is not None:
        changes["tags"] = Jsonb(normalize_tags(body.tags))
    # A date that was sent as null or blank is being cleared: no start date means "now",
    # no stop date means "never". A date that was not sent stays as it is.
    if "publish_at" in body.model_fields_set:
        changes["publish_at"] = parse_publish_at(body.publish_at) or datetime.now(UTC)
    if "expires_at" in body.model_fields_set:
        changes["expires_at"] = parse_expires_at(body.expires_at)
    return changes


def _rss_changes(policy: str, body: PostPatch) -> dict:
    """The category's policy is applied when the choice or the category is sent."""
    if body.include_in_rss is None and (body.category_id is None or policy not in ("include", "exclude")):
        return {}
    return {"include_in_rss": post_included_in_rss(policy, bool(body.include_in_rss))}


def edit_post(post_id: int, body: PostPatch, user: dict, *, request: Request | None = None) -> dict:
    """Change a blog post, and announce it when it first comes out."""
    require_not_demo_mode("Updating blog posts")
    if body.title is not None and not body.title.strip():
        raise HTTPException(status_code=400, detail="Post title cannot be empty")
    changes = _sent_changes(body)
    with pool.connection() as conn, conn.transaction():
        prev = queries.lock_post(conn, post_id)
        if not prev:
            raise HTTPException(status_code=404, detail="Blog post not found")
        policy = _rss_policy(conn, prev["category_id"] if body.category_id is None else body.category_id)
        queries.update_post(conn, post_id, {**changes, **_rss_changes(policy, body)})
        saved = queries.post(conn, post_id)
        if changes.get("publish_at") or changes.get("expires_at"):
            _check_dates(conn, saved["publish_at"], saved["expires_at"])  # raising rolls the change back
        post = row_to_post(saved)
        was_pending = prev["pending_announcement"] or ""
        if "notify_subscribers" in body.model_fields_set:
            send_subscribers = body.notify_subscribers
        elif was_pending:
            send_subscribers = was_pending == "subscribers"
        else:
            # A draft published without saying: subscribers are told, as for a new post.
            send_subscribers = not prev["is_published"]
        pending = ""
        if post["computed_status"] == "scheduled":
            pending = "subscribers" if send_subscribers else "staff"
        if pending != was_pending:
            queries.set_pending_announcement(conn, post_id, pending)
            post["notify_on_publish"] = pending == "subscribers"
        if post["is_published"] and (not prev["is_published"] or was_pending or body.notify_subscribers):
            announce(conn, post, send_subscribers=send_subscribers, request=request, not_to=user.get("email", ""))
    record_audit(user["username"], "blog.post_update", "blog_posts", str(post_id), f"Updated blog post #{post_id}")
    return post


def remove_post(post_id: int) -> str:
    """Remove a post and its picture. Returns its title."""
    with pool.connection() as conn:
        row = queries.delete_post(conn, post_id)
        if not row:
            raise HTTPException(status_code=404, detail="Blog post not found")
    if row["image_key"]:
        remove_storage_objects([row["image_key"]])
    return row["title"]
