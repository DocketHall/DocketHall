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

"""Telling staff and subscribers about a post once the public can read it."""
from __future__ import annotations

from datetime import datetime, UTC

from fastapi import Request

from . import queries
from .helpers import row_to_post
from ....audit import record_audit
from ....auth.config import is_demo_mode
from ....db import pool
from ....mail import send_notification_email
from ....registry import is_public_card_enabled
from ....rows import Conn
from ....subscriptions import notify_topic_subscribers


def announce(conn: Conn, post: dict, *, send_subscribers: bool, request: Request | None, not_to: str = "") -> None:
    """Does nothing while the public cannot read the post. `not_to` is the address of whoever publishes it."""
    if post["computed_status"] != "published" or not post["category_is_public"]:
        return
    link_path = f"/#blog/{post['slug']}"
    summary_text = post["lead_in"] or post["title"]
    send_notification_email(
        "blog_published",
        f"[DocketHall] New Blog Post: {post['title']}",
        f"A blog article was published in {post['category_name']}: {post['title']}\n\n{summary_text}",
        link_path=link_path,
        request=request,
        conn=conn,
        not_to=not_to,
    )
    if send_subscribers and post["category_allow_subscriptions"]:
        notify_topic_subscribers(
            "blog",
            f"[DocketHall] {post['category_name']}: {post['title']}",
            f"{post['title']}\n\n{summary_text}",
            link_path=link_path,
            request=request,
            conn=conn,
        )


def run_scheduled_publishing(request: Request | None = None) -> int:
    """Announce scheduled posts whose publish time has arrived.

    Each post is claimed (its pending flag cleared) before anything is sent, so overlapping
    or repeated runs never notify twice.
    """
    if is_demo_mode() or not is_public_card_enabled("blog"):
        return 0
    with pool.connection() as conn, conn.transaction():
        due = [
            (row_to_post(queries.post(conn, r["id"])), r["pending_announcement"])
            for r in queries.claim_due_announcements(conn, datetime.now(UTC))
        ]
        for post, pending in due:
            record_audit("system", "blog.scheduled_publish", "blog_posts", str(post["id"]), f"Scheduled blog post '{post['title']}' went live", conn=conn)
            announce(conn, post, send_subscribers=pending == "subscribers", request=request)
    return len(due)
