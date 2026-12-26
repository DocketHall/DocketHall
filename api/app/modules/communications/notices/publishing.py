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

"""Telling people about a notice when it is published, and publishing scheduled ones on time."""
from fastapi import Request

from . import queries
from ....audit import record_audit
from ....auth.config import is_demo_mode
from ....db import pool
from ....mail import send_notification_email
from ....registry import is_module_enabled
from ....rows import Conn, Row
from ....subscriptions import notify_topic_subscribers


def announce(conn: Conn, notice: Row, article: str, request: Request | None) -> None:
    """`article` is what the message says before the kind of notice, such as "A new"."""
    send_notification_email(
        "notices_published",
        f"[DocketHall] {notice['title']}",
        f"{article} {notice['category'].replace('_', ' ')} was published: {notice['title']}\n\n{notice['summary'] or ''}",
        link_path=f"/#notices/{notice['id']}",
        request=request,
        conn=conn,
    )
    if notice["notify_subscribers"]:
        notify_topic_subscribers(
            "notices",
            f"[DocketHall] {notice['title']}",
            f"{notice['title']}\n\n{notice['summary'] or ''}".strip(),
            link_path=f"/#notices/{notice['id']}",
            request=request,
            conn=conn,
        )


def run_scheduled_publishing(request: Request | None = None) -> int:
    """Publish draft notices whose explicit scheduled_publish_at timestamp has arrived."""
    if is_demo_mode() or not is_module_enabled("communications"):
        return 0
    with pool.connection() as conn, conn.transaction():
        published = queries.publish_due_notices(conn)
        for r in published:
            record_audit("system", "notice.scheduled_publish", "city_notices", str(r["id"]), f"[{r['category']}] {r['title']}", conn=conn)
            announce(conn, r, "A scheduled", request)
    return len(published)
