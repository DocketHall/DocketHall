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

"""Publishing something people can sign up to hear about: a notice, a blog post, a record or an agenda.

Subscribers are emailed once, when it is first published, and whoever publishes it agrees to that first. Hiding it
and publishing it again emails nobody. A module calls `ask_to_publish` when staff publish or schedule something, and
`announce` when the public can read it, in the same transaction. The scheduler only calls `announce`: staff agreed
when they set the time.
"""
from collections.abc import Sequence
from datetime import datetime

from .ask_first import ask_first
from .civic_time import city_timezone
from .dates import date_and_time
from .mail import is_set_up
from .rows import Conn
from .subscriptions import count_recipients, notify_topic_subscribers, topic_label

# For a question about deleting something that residents can read.
STILL_PUBLIC = "It is public now, and links to it stop working."
_PUBLIC = "Anyone can then read it on the city's website."


def who_is_emailed(conn: Conn, topic: str) -> str:
    """The line of a question that says how many people it emails."""
    count = count_recipients(conn, topic)
    about = topic_label(topic)
    if not count:
        return f"This emails nobody now: no one is signed up for {about}, or outgoing email is off."
    people = "1 person" if count == 1 else f"{count} people"
    return f"This emails {people} signed up for {about}. A sent email cannot be recalled."


def who_is_told(conn: Conn, emails: Sequence[str], what: str = "about it", *, who: str = "") -> str:
    """The line of a question that says which of the people it is about are emailed. "" in `emails` is a missing address.

    `who` names one person whose address the reader may not see."""
    given = [email for email in emails if email]
    if not emails:
        return ""
    if not given:
        return "No email address was given, so tell them yourself."
    if not is_set_up(conn):
        return "Outgoing email is not set up, so tell them yourself."
    who = (who or given[0]) if len(emails) == 1 else "1 person" if len(given) == 1 else f"{len(given)} people"
    line = f"{who} {'is' if len(given) == 1 else 'are'} emailed {what}."
    missing = len(emails) - len(given)
    return f"{line} {missing} gave no email address, so tell them yourself." if missing else line


def was_told(email: str, sent: object, *, who: str = "") -> str:
    """The same afterwards, for the answer of a change that emails one person. `sent` is what the mailer answered."""
    if sent:
        return f"{who or email} was emailed."
    if not email:
        return "No email address was given, so tell them yourself."
    return "No email was sent, because outgoing email is not set up. Tell them yourself."


def _was_published(conn: Conn, topic: str, item_id: int) -> bool:
    return conn.execute(
        "SELECT 1 FROM first_publications WHERE topic = %s AND item_id = %s", (topic, item_id)
    ).fetchone() is not None


def ask_to_publish(
    conn: Conn, topic: str, item_id: int, name: str, *, emails: bool = True, goes_out: datetime | None = None,
    verb: str = "Publish", because: Sequence[str] = (), reason: str = "",
) -> str:
    """Ask before `name`, such as 'the notice "Water off"', becomes public. `emails` is what staff chose, if they can.

    With `goes_out`, staff set the time, and the scheduler does not ask again.
    """
    first = not _was_published(conn, topic, item_id)
    told = who_is_emailed(conn, topic) if first else "It was published before, so subscribers are not emailed again."
    when = _PUBLIC
    if goes_out:
        verb = "Schedule"
        when = f"It is published on {date_and_time(goes_out.astimezone(city_timezone(conn)))}. {_PUBLIC}"
    return ask_first(
        "publish", f"{verb} {name}?", because=[*because, when, told if emails else ""],
        button=f"{verb} and Email" if emails and first else verb, reason=reason,
    )


def announce(conn: Conn, topic: str, item_id: int, subject: str, body: str, *, link_path: str, emails: bool = True) -> None:
    """Note that this is public now, and email subscribers if it never was before."""
    first = conn.execute(
        "INSERT INTO first_publications (topic, item_id) VALUES (%s, %s) ON CONFLICT DO NOTHING RETURNING item_id",
        (topic, item_id),
    ).fetchone()
    if first and emails:
        notify_topic_subscribers(topic, subject, body, link_path=link_path, conn=conn)
