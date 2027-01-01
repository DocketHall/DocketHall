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


from ....text.stand_ins import SYSTEM
from . import queries
from ....subscriptions import announcements
from .helpers import row_to_post
from .plain_text import plain_text
from ....audit import record_audit
from ....auth.config import is_demo_mode
from ....values.dates import parse_optional_timestamp
from ....db import pool
from ....messages.mail import send_notification_email
from ....registry import is_public_card_enabled
from ....db.rows import Conn

TOPIC = "blog"


def ask_to_publish(conn: Conn, post: dict, *, emails: bool) -> None:
    """Ask staff before a post goes out, now or on its date. Nobody can read one in a hidden category, or past its last day."""
    if post["computed_status"] not in ("published", "scheduled") or not post["category_is_public"]:
        return
    announcements.ask_to_publish(
        conn, TOPIC, post["id"], f'"{post["title"]}"', emails=emails and post["category_allow_subscriptions"],
        goes_out=parse_optional_timestamp(post["publish_at"]) if post["computed_status"] == "scheduled" else None,
    )


def announce(conn: Conn, post: dict, *, send_subscribers: bool, actor: str) -> None:
    """Does nothing while the public cannot read the post. `actor` is who publishes it, or "" on a schedule."""
    if post["computed_status"] != "published" or not post["category_is_public"]:
        return
    link_path = f"/#blog/{post['slug']}"
    summary_text = post["lead_in"] or post["title"]
    send_notification_email(
        "blog_published",
        f"New Blog Post: {post['title']}",
        f"A blog article was published in {post['category_name']}: {post['title']}\n\n{summary_text}",
        link_path=link_path,
        conn=conn,
        actor=actor,
    )
    announcements.announce(
        conn, TOPIC, post["id"], f"{post['category_name']}: {post['title']}",
        "\n\n".join(part for part in (post["title"], post["lead_in"], plain_text(post["body"])) if part),
        link_path=link_path, emails=send_subscribers and post["category_allow_subscriptions"],
    )


def run_scheduled_publishing() -> int:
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
            record_audit(SYSTEM, "blog.scheduled_publish", "blog_posts", str(post["id"]), f"Scheduled blog post '{post['title']}' went live", conn=conn)
            announce(conn, post, send_subscribers=pending == "subscribers", actor="")
    return len(due)
