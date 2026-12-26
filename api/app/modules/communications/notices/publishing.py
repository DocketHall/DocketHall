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
from fastapi import HTTPException

from . import queries
from ....audit import record_audit
from ....auth.config import is_demo_mode
from ....dates import long_date
from ....db import pool
from ....mail import send_notification_email
from ....registry import is_module_enabled
from ....rows import Conn, Row
from ....subscriptions import count_recipients, notify_topic_subscribers

_TOPIC = "notices"


def recipients() -> int:
    """How many subscribers would be told if a notice were published now."""
    with pool.connection() as conn:
        return count_recipients(conn, _TOPIC)


def require_confirmed(conn: Conn, confirmed: int) -> None:
    """Refuse to send, or to schedule sending, to more people than staff were told and agreed to."""
    count = count_recipients(conn, _TOPIC)
    if count > confirmed:
        raise HTTPException(
            status_code=409,
            detail=f"Publishing this emails {count} subscriber{'' if count == 1 else 's'}. Publish it again from the Notices screen to confirm.",
        )


def _details(notice: Row) -> str:
    """What the public page says about a notice, for people who read it in their email."""
    deadline = notice["deadline_at"]
    parts = (
        notice["title"],
        notice["summary"],
        notice["body"],
        f"Deadline: {long_date(deadline)}" if deadline else "",
        f"Contact: {notice['contact_info']}" if notice["contact_info"] else "",
    )
    return "\n\n".join(part for part in parts if part)


def announce(conn: Conn, notice: Row, article: str, *, not_to: str = "") -> None:
    """`article` is what the message says before the kind of notice, such as "A new". `not_to` is the publisher's address."""
    send_notification_email(
        "notices_published",
        f"[DocketHall] {notice['title']}",
        f"{article} {notice['category'].replace('_', ' ')} was published: {notice['title']}\n\n{notice['summary'] or ''}",
        link_path=f"/#notices/{notice['id']}",
        conn=conn,
        not_to=not_to,
    )
    if notice["notify_subscribers"]:
        notify_topic_subscribers(
            _TOPIC,
            f"[DocketHall] {notice['title']}",
            _details(notice),
            link_path=f"/#notices/{notice['id']}",
            conn=conn,
        )


def run_scheduled_publishing() -> int:
    """Publish draft notices whose explicit scheduled_publish_at timestamp has arrived."""
    if is_demo_mode() or not is_module_enabled("communications"):
        return 0
    with pool.connection() as conn, conn.transaction():
        published = queries.publish_due_notices(conn)
        for r in published:
            record_audit("system", "notice.scheduled_publish", "city_notices", str(r["id"]), f"[{r['category']}] {r['title']}", conn=conn)
            announce(conn, r, "A scheduled")
    return len(published)
