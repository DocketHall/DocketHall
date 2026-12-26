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


"""Emailing the answers to a form to the addresses set on it.

Each answer has its own message until many arrive at once. The rest then wait and are sent together, so nothing is
lost and nobody can fill an inbox by answering a form over and over. ``forward_status`` says how each answer stands.
"""
from datetime import timedelta

from fastapi import Request

from . import queries
from .... import mail
from ....db import pool
from ....email_addresses import parse_and_validate_forward_emails
from ....public_limits import within_limit
from ....rate_limit import check_form_forward_email_rate_limit
from ....rows import Conn, Row, require_row
from .questions import answer_text, questions_on

_COMBINED_EVERY_SECONDS = 600
_MOST_IN_ONE_MESSAGE = 100
_LONGEST_MESSAGE = 200_000
# As long as the outbox keeps a message. After a restore or a long time switched off, older ones are not sent.
_GIVE_UP_AFTER = timedelta(days=3)


def _recipients(form: Row) -> list[str]:
    return parse_and_validate_forward_emails((form["forward_emails"] or "").strip(), strict=False)


def _as_text(form: Row, answer: Row) -> str:
    sender = answer["submitter_name"] or "Anonymous"
    contact = ", ".join(filter(None, (answer["submitter_email"], answer["submitter_phone"])))
    given = answer["responses"] if isinstance(answer["responses"], dict) else {}
    return "\n".join([
        f"Submission ID: #{answer['id']}",
        f"Submitted By: {sender}" + (f" ({contact})" if contact else ""),
        "",
        "Responses:",
        *(f"- {q.get('label', q['key'])}: {answer_text(given.get(q['key'], ''))}" for q in questions_on(form)),
    ])


def _send(conn: Conn, form: Row, recipients: list[str], about: str, text: str, request: Request | None = None) -> str:
    """Queue one message. Returns the status of the answers in it."""
    queued = mail.send_direct_email(
        recipients,
        f"[DocketHall] Form Submission: {form['title']} ({about})",
        f"Form: {form['title']}\n{text}",
        link_path="/app#forms-manage",
        request=request,
        conn=conn,
    )
    return "sent" if queued else "not_sent"


def forward(conn: Conn, form: Row, answer_id: int, request: Request) -> None:
    """Send the whole answer to the addresses set on the form, or leave it to wait when many have just been sent."""
    recipients = _recipients(form)
    if not recipients:
        return
    status = "waiting"
    if check_form_forward_email_rate_limit(form["id"]):
        answer = require_row(queries.submission_to_forward(conn, answer_id))
        status = _send(conn, form, recipients, f"#{answer_id}", _as_text(form, answer), request)
    queries.set_forward_status(conn, [answer_id], status)


def _send_together(conn: Conn, form: Row) -> None:
    waiting = queries.lock_waiting_submissions(conn, form["id"], _MOST_IN_ONE_MESSAGE)
    recipients = _recipients(form)
    if not recipients:  # Staff have removed the addresses.
        queries.set_forward_status(conn, [a["id"] for a in waiting], "not_sent")
        return
    if not waiting or not within_limit("forms_forward_together", str(form["id"]), 1, _COMBINED_EVERY_SECONDS):
        return
    texts: list[str] = []
    for answer in waiting:
        text = _as_text(form, answer)
        if texts and sum(map(len, texts)) + len(text) > _LONGEST_MESSAGE:
            break
        texts.append(text)
    count = len(texts)
    status = _send(
        conn, form, recipients, f"{count} response{'' if count == 1 else 's'}",
        "Many responses arrived at once, so these are sent together.\n\n" + "\n\n----------\n\n".join(texts),
    )
    queries.set_forward_status(conn, [a["id"] for a in waiting[:count]], status)


def send_waiting_answers() -> None:
    """Send each form's waiting answers together, at most one message per form every ten minutes."""
    with pool.connection() as conn:
        queries.give_up_forwarding(conn, _GIVE_UP_AFTER)
        forms = queries.forms_with_waiting_answers(conn)
    for form in forms:
        with pool.connection() as conn, conn.transaction():
            _send_together(conn, form)
