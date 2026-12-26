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

from . import forwarding, queries
from .... import mail
from ....db import pool
from ....field_errors import field_error
from ....mail import send_notification_email
from ....public_limits import enforce_visitor_limit, may_add_when_full
from ....rate_limit import check_public_confirm_email_rate_limit
from ....rows import Conn, Row
from ....tenancy import get_current_tenant_slug
from .definitions import lock_open_form, shown_results
from .models import FormSubmitIn
from .polls import check_voter
from .questions import known_answers, questions_on, refuse_oversized, require_answers, require_date_order

_MAX_SUBMISSIONS_PER_FORM = 10000
_MAX_ANSWERS_PER_VISITOR_AN_HOUR = 100  # people at a library or City Hall share one address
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


def _check_sender(conn: Conn, form: Row, name: str, email: str, phone: str, user: dict | None) -> tuple[str, str]:
    """Refuse a sender the form does not accept. Returns the keys that recognise a voter, empty for a form."""
    allow_anonymous = bool(form["allow_anonymous"])
    if form["form_kind"] == "poll":
        return check_voter(conn, form["id"], allow_anonymous, user)
    if not allow_anonymous and not name:
        raise field_error("Enter your name", "submitter_name")
    if not allow_anonymous and not (email or phone):
        raise field_error("Enter an email or a phone number, so the city can reply to you", "submitter_email", "submitter_phone")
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
    forwarding.forward(conn, form, answer.number, request)


def _confirm(conn: Conn, form: Row, answer: _Answer, request: Request) -> bool:
    """Thank the sender. Anyone can type someone else's address, so this repeats nothing that was typed.

    True when the limit for one address held the message back.
    """
    if "@" not in answer.email:
        return False
    if not check_public_confirm_email_rate_limit(answer.email, "form"):
        return True
    did = "voting in" if form["form_kind"] == "poll" else "submitting"
    mail.send_direct_email(
        [answer.email],
        f"[DocketHall] Confirmation: {form['title']}",
        f"Hello,\n\nThank you for {did} '{form['title']}'. Your confirmation ID is #{answer.number}. "
        "You do not need to do anything more. If you have questions, contact City Hall and give that ID.",
        link_path="/#forms",
        request=request,
        conn=conn,
    )
    return False


def submit(form_id: int, body: FormSubmitIn, user: dict | None, *, request: Request) -> dict:
    """Check and save an answer, and queue the emails about it with it."""
    name, email = body.submitter_name.strip(), body.submitter_email.strip()
    phone = body.submitter_phone
    with pool.connection() as conn, conn.transaction():
        form = lock_open_form(conn, form_id)
        questions = questions_on(form)
        user_key, email_key = _check_sender(conn, form, name, email, phone, user)
        refuse_oversized(body.responses)
        responses = known_answers(questions, body.responses)
        require_answers(questions, responses)
        require_date_order(questions, responses)
        enforce_visitor_limit(request, f"form_answers:{form_id}", _MAX_ANSWERS_PER_VISITOR_AN_HOUR, 3600)
        is_full = queries.count_unarchived_submissions(conn, form_id) >= _MAX_SUBMISSIONS_PER_FORM
        if is_full and not may_add_when_full(request, f"form_answers:{form_id}"):
            raise HTTPException(status_code=429, detail="Submission limit reached for this form")
        saved = queries.insert_submission(conn, {
            "form_id": form_id,
            "submitter_name": name,
            "submitter_email": email,
            "submitter_phone": phone,
            "responses": json.dumps(responses),
            "voter_user_key": user_key,
            "voter_email_key": email_key,
        })
        results = shown_results(conn, form)
        answer = _Answer(saved["id"], name, email, responses)
        _tell_staff(conn, form, answer, request)
        _forward(conn, form, answer, request)
        held = _confirm(conn, form, answer, request)
    return {
        "id": saved["id"],
        "form_id": form_id,
        "created_at": saved["created_at"].isoformat() if saved["created_at"] else None,
        "poll_results": results,
        **({"receipt_held_back": True} if held else {}),
    }
