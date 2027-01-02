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

"""Whether the person something is about is emailed: `who_is_told` before, in the question, and `was_told` afterwards.

Every module uses these, so that nobody is left to think that a resident knows. Emails to the subscribers of a topic
are in announcements.py.
"""
from collections.abc import Sequence

from .mail import is_set_up
from ..db.rows import Conn


def who_is_told(conn: Conn, emails: Sequence[str | None], what: str = "about it", *, who: str = "") -> str:
    """The line of a question that says which of the people it is about are emailed. "" or None in `emails` is a missing address.

    `who` names one person whose address the reader may not see."""
    given = [email for email in emails if email]
    if not emails:
        return ""
    if not given:
        return "No email address was given or confirmed, so tell them yourself."
    if not is_set_up(conn):
        return "Outgoing email is not set up, so tell them yourself."
    who = (who or given[0]) if len(emails) == 1 else "1 person" if len(given) == 1 else f"{len(given)} people"
    line = f"{who} {'is' if len(given) == 1 else 'are'} emailed {what}."
    missing = len(emails) - len(given)
    return f"{line} {missing} gave no email address, so tell them yourself." if missing else line


def was_told(email: str | None, sent: object, *, who: str = "") -> str:
    """The same afterwards, for the answer of a change that emails one person. `sent` is what the mailer answered."""
    if sent:
        return f"{who or email} was emailed."
    if not email:
        return "No email address was given or confirmed, so tell them yourself."
    return "No email was sent, because outgoing email is not set up. Tell them yourself."
