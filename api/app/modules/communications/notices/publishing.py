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
from ....text.stand_ins import SYSTEM
from . import queries
from ....subscriptions import announcements
from ....audit import record_audit
from ....auth.config import is_demo_mode
from ....values.dates import long_date
from ....db import pool
from ....messages.mail import send_notification_email
from ....registry import is_module_enabled
from ....db.rows import Conn, Row
from ....text.words import in_sentence

_TOPIC = "notices"


def ask_to_publish(conn: Conn, notice: Row) -> None:
    """Ask staff before a notice goes out, now or on its date."""
    announcements.ask_to_publish(
        conn, _TOPIC, notice["id"], f'"{notice["title"]}"', emails=notice["notify_subscribers"],
        goes_out=notice["scheduled_publish_at"],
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


def announce(conn: Conn, notice: Row, article: str, *, actor: str) -> None:
    """`article` is what the message says before the kind of notice, such as "A new". `actor` is who publishes it, or "" on a schedule.

    Does nothing while the public cannot read it.
    """
    if not queries.is_public_now(conn, notice["id"]):
        return
    send_notification_email(
        "notices_published",
        f"{notice['title']}",
        f"{article} {in_sentence('notice_category', notice['category'])} was published: {notice['title']}\n\n{notice['summary'] or ''}",
        link_path=f"/#notices/{notice['id']}",
        conn=conn,
        actor=actor,
    )
    announcements.announce(
        conn, _TOPIC, notice["id"], f"{notice['title']}", _details(notice),
        link_path=f"/#notices/{notice['id']}", emails=notice["notify_subscribers"],
    )


def run_scheduled_publishing() -> int:
    """Publish draft notices whose explicit scheduled_publish_at timestamp has arrived."""
    if is_demo_mode() or not is_module_enabled("communications"):
        return 0
    with pool.connection() as conn, conn.transaction():
        published = queries.publish_due_notices(conn)
        for r in published:
            record_audit(SYSTEM, "notice.scheduled_publish", "city_notices", str(r["id"]), f"[{r['category']}] {r['title']}", conn=conn)
            announce(conn, r, "A scheduled", actor="")
    return len(published)
