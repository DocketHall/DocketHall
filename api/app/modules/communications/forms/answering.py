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

"""Taking an answer to a form or poll from the public, and telling the people who should know."""
import json
import threading
import time
from dataclasses import dataclass
from typing import Any

from fastapi import HTTPException, Request

from . import queries
from .... import mail
from ....email_addresses import parse_and_validate_forward_emails
from ....db import pool
from ....field_errors import field_error
from ....mail import send_notification_email
from ....rate_limit import check_form_forward_email_rate_limit, check_public_confirm_email_rate_limit
from ....rows import Conn, Row
from ....tenancy import get_current_tenant_slug
from .definitions import lock_open_form, shown_results
from .models import FormSubmitIn
from .polls import check_voter
from .questions import answer_text, known_answers, questions_on, refuse_oversized, require_answers

_MAX_SUBMISSIONS_PER_FORM = 10000
_FORM_NOTIFY_COOLDOWN_SECONDS = 300.0
_FORM_NOTIFY_LAST: dict[tuple[str, int], float] = {}
_FORM_NOTIFY_LOCK = threading.Lock()


def _should_send_form_notification(form_id: int) -> bool:
    now = time.monotonic()
    key = (get_current_tenant_slug() or "default", form_id)
    with _FORM_NOTIFY_LOCK:
        last = _FORM_NOTIFY_LAST.get(key)
        if last is not None and now - last < _FORM_NOTIFY_COOLDOWN_SECONDS:
            return False
        _FORM_NOTIFY_LAST[key] = now
        return True


@dataclass(frozen=True)
class _Answer:
    """An answer that has been saved."""

    number: int
    name: str
    email: str
    responses: dict[str, Any]


def _check_sender(conn: Conn, form: Row, name: str, email: str, user: dict | None) -> tuple[str, str]:
    """Refuse a sender the form does not accept. Returns the keys that recognise a voter, empty for a form."""
    allow_anonymous = bool(form["allow_anonymous"])
    if form["form_kind"] == "poll":
        return check_voter(conn, form["id"], allow_anonymous, user)
    if not allow_anonymous and (not name or not email):
        missing = [f for f, v in (("submitter_name", name), ("submitter_email", email)) if not v]
        raise field_error("Name and email are required for this form", *missing)
    return "", ""


def _tell_staff(conn: Conn, form: Row, answer: _Answer, request: Request) -> None:
    if not _should_send_form_notification(form["id"]):
        return
    send_notification_email(
        "forms_submitted",
        f"[DocketHall] New Submission: {form['title']}",
        f"A new response was submitted for '{form['title']}' by {answer.name or 'Anonymous'}.",
        link_path="/app#forms-manage",
        request=request,
        conn=conn,
    )


def _forward(conn: Conn, form: Row, answer: _Answer, request: Request) -> None:
    """Send the whole answer to the addresses set on the form."""
    recipients = parse_and_validate_forward_emails((form["forward_emails"] or "").strip(), strict=False)
    if not recipients or not check_form_forward_email_rate_limit(form["id"]):
        return
    lines = [
        f"Form: {form['title']}",
        f"Submission ID: #{answer.number}",
        f"Submitted By: {answer.name or 'Anonymous'}" + (f" ({answer.email})" if answer.email else ""),
        "",
        "Responses:",
        *(f"- {q.get('label', q['key'])}: {answer_text(answer.responses.get(q['key'], ''))}" for q in questions_on(form)),
    ]
    mail.send_direct_email(
        recipients,
        f"[DocketHall] Form Submission: {form['title']} (#{answer.number})",
        "\n".join(lines),
        link_path="/app#forms-manage",
        request=request,
        conn=conn,
    )


def _confirm(conn: Conn, form: Row, answer: _Answer, request: Request) -> None:
    """Thank the sender. Anyone can type someone else's address, so this repeats nothing that was typed."""
    if "@" not in answer.email or not check_public_confirm_email_rate_limit(answer.email):
        return
    mail.send_direct_email(
        [answer.email],
        f"[DocketHall] Confirmation: {form['title']}",
        f"Hello,\n\nThank you for submitting '{form['title']}'. Your confirmation ID is #{answer.number}.",
        link_path="/#forms",
        request=request,
        conn=conn,
    )


def submit(form_id: int, body: FormSubmitIn, user: dict | None, *, request: Request) -> dict:
    """Check and save an answer, and queue the emails about it with it."""
    name, email = body.submitter_name.strip(), body.submitter_email.strip()
    with pool.connection() as conn, conn.transaction():
        form = lock_open_form(conn, form_id)
        questions = questions_on(form)
        user_key, email_key = _check_sender(conn, form, name, email, user)
        refuse_oversized(body.responses)
        responses = known_answers(questions, body.responses)
        if queries.count_submissions(conn, form_id) >= _MAX_SUBMISSIONS_PER_FORM:
            raise HTTPException(status_code=429, detail="Submission limit reached for this form")
        require_answers(questions, responses)
        saved = queries.insert_submission(conn, {
            "form_id": form_id,
            "submitter_name": name,
            "submitter_email": email,
            "responses": json.dumps(responses),
            "voter_user_key": user_key,
            "voter_email_key": email_key,
        })
        results = shown_results(conn, form)
        answer = _Answer(saved["id"], name, email, responses)
        for send in (_tell_staff, _forward, _confirm):
            send(conn, form, answer, request)
    return {
        "id": saved["id"],
        "form_id": form_id,
        "created_at": saved["created_at"].isoformat() if saved["created_at"] else None,
        "poll_results": results,
    }
