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

"""Action items about the blog for the notification bell."""
from __future__ import annotations

from ....notification_items import snippet
from ....rows import Cursor


def blog_comment_items(cur: Cursor) -> list[dict]:
    """Comments awaiting moderation."""
    items: list[dict] = []
    cur.execute(
        """
        SELECT c.id, p.title, c.author_name, c.body, c.created_at
        FROM blog_comments c
        JOIN blog_posts p ON p.id = c.post_id
        WHERE c.status = 'pending'
        ORDER BY c.id DESC
        LIMIT 20
        """
    )
    for r in cur.fetchall():
        cid, ptitle, author, body, created_at = r["id"], r["title"], r["author_name"], r["body"], r["created_at"]
        items.append({
            "key": f"blog-comment-{cid}",
            "category": "blog",
            "badge": "Blog Comment",
            "severity": "action",
            "title": ptitle,
            "detail": f"From {author}: {snippet(body)}",
            "route": "#blog-manage/comments",
            "created_at": created_at.isoformat() if created_at else "",
        })
    return items
