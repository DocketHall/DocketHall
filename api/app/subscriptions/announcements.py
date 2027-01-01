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
from collections.abc import Collection, Sequence
from datetime import datetime

from ..saving.ask_first import ask_first
from ..values.civic_time import city_timezone
from ..values.dates import date_and_time
from ..db.rows import Conn
from . import count_recipients, notify_topic_subscribers, topic_label
from ..text.words import counted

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


def new_to_public(conn: Conn, topic: str, item_ids: Collection[int]) -> set[int]:
    """Which of these the public could never read before."""
    known = conn.execute(
        "SELECT item_id FROM first_publications WHERE topic = %s AND item_id = ANY(%s)", (topic, list(item_ids))  # harmless: reading the others too changes nothing
    ).fetchall()
    return set(item_ids) - {row["item_id"] for row in known}


def who_hears(conn: Conn, topic: str, item_ids: Collection[int]) -> str:
    """The line of a question that says who is emailed when these become public."""
    if new_to_public(conn, topic, item_ids):
        return who_is_emailed(conn, topic)
    return f"{'It was' if len(item_ids) == 1 else 'They were'} published before, so subscribers are not emailed."


def ask_to_publish(
    conn: Conn, topic: str, item_id: int, name: str, *, emails: bool = True, goes_out: datetime | None = None,
    verb: str = "Publish", because: Sequence[str] = (), reason: str = "",
) -> str:
    """Ask before `name`, such as 'the notice "Water off"', becomes public. `emails` is what staff chose, if they can.

    With `goes_out`, staff set the time, and the scheduler does not ask again.
    """
    first = new_to_public(conn, topic, [item_id])
    told = who_hears(conn, topic, [item_id])
    when = _PUBLIC
    if goes_out:
        verb = "Schedule"
        when = f"It is published on {date_and_time(goes_out.astimezone(city_timezone(conn)))}. {_PUBLIC}"
    return ask_first(
        "publish", f"{verb} {name}?", because=[*because, when, told if emails else "Subscribers are not emailed."],
        # Somebody may sign up before a scheduled one goes out.
        button=f"{verb} and Email" if emails and first and (goes_out or count_recipients(conn, topic)) else verb, reason=reason,
    )


def ask_to_make_public(name: str) -> None:
    """Ask before `name`, such as 'the page “Parks”', becomes public. For what has no subscribers to email."""
    ask_first("publish", f"Publish {name}?", because=[_PUBLIC], button="Publish")


def ask_to_show(name: str, count: int, thing: str, *, verb: str = "Show", because: Sequence[str] = ()) -> None:
    """Ask before `name`, such as 'the album “Parade”', is no longer hidden, if that makes anything in it public."""
    if count or any(because):
        become = f"{counted(count, thing)} in it {'becomes' if count == 1 else 'become'} public." if count else ""
        ask_first("show", f"{verb} {name}?", because=[become, *because], button=verb)


def note_public(conn: Conn, topic: str, item_ids: Collection[int]) -> set[int]:
    """Note that these are public, and return those that never were before: the ones to email subscribers about.

    A caller that emails nobody calls it too, and they are then not emailed later either.
    """
    new = conn.execute(
        "INSERT INTO first_publications (topic, item_id) SELECT %s, unnest(%s::int[]) ON CONFLICT DO NOTHING RETURNING item_id",
        (topic, list(item_ids)),
    ).fetchall()
    return {row["item_id"] for row in new}


def announce(conn: Conn, topic: str, item_id: int, subject: str, body: str, *, link_path: str, emails: bool = True) -> None:
    """Note that this is public now, and email subscribers if it never was before."""
    if note_public(conn, topic, [item_id]) and emails:
        notify_topic_subscribers(topic, subject, body, link_path=link_path, conn=conn)
