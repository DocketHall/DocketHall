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

"""The one way the server asks "are you sure?" before it goes on.

A rule that lets somebody go ahead only once they know what will happen calls `ask_first`. The request is refused
with the question, nothing is saved, and the web app (`web/src/core/http.ts`) shows it and sends the same request
again with the answer. So the server alone decides when to ask, and no screen has to know the rule.

An answer counts only for the question as it was shown. When the facts change in between (5 subscribers are now
50), the question reads differently and is asked again.
"""

import hashlib
import json
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any
from urllib.parse import unquote

from fastapi import HTTPException
from starlette.types import ASGIApp, Receive, Scope, Send
from ..audit import reset_audit_auth_note, start_audit_auth_note
from ..text.words import counted

HEADER = "x-confirmed"

# A reason is kept in a log for others to read, so "ok" is not one.
MIN_REASON = 8
MAX_REASON = 500
_MAX_ANSWERS = 10

_Answers = dict[str, dict[str, str]]
_headers: ContextVar[dict[str, str] | None] = ContextVar("sent_headers", default=None)


class AskFirst(HTTPException):
    """Not refused for good: the person has to answer `question` first."""

    def __init__(self, question: dict[str, Any], text: str):
        # `detail` stays plain text for the assistant, the logs and other programs that call the API.
        super().__init__(status_code=409, detail=text)
        self.question = question


def ask_first(
    key: str,
    title: str,
    *,
    because: str | Sequence[str] = "",
    button: str,
    danger: bool = False,
    reason: str = "",
    about: object = None,
) -> str:
    """Go on only when the person who sent this request has agreed to exactly this. Answers their reason, or "".

    `title` is the question and names the record. `because` is what will happen, or the list of what stands in the
    way. `button` says what is done, never "OK". With `reason`, the label of the box, they must write why.
    `about` is what they saw but the question does not repeat, such as the text of an email: asked again once it changes.
    Check first that they may do this at all: this does not.
    """
    lines = [because] if isinstance(because, str) else list(because)
    lines = [line for line in lines if line]
    seen = hashlib.sha256(json.dumps([key, title, lines, *([about] if about is not None else [])], default=str).encode()).hexdigest()[:16]
    given = read_answers(sent_header(HEADER)).get(key) or {}
    why = given.get("reason", "").strip()
    if given.get("seen") == seen and (not reason or MIN_REASON <= len(why) <= MAX_REASON):
        return why if reason else ""
    question = {
        "key": key, "seen": seen, "title": title, "because": lines, "button": button, "danger": danger,
        "reason": reason, "min_reason": MIN_REASON, "max_reason": MAX_REASON,
    }
    raise AskFirst(question, " ".join([title, *lines]))


def ask_to_delete(what: str, *, because: Sequence[str] = ()) -> None:
    """Ask before `what`, such as "reservation RES-1", is deleted for good. `because` says what else goes or who is told."""
    ask_first("delete", f"Delete {what}?", because=[*because, "This cannot be undone."], button="Delete", danger=True)


def ask_to_replace(old: str, new: str, *, because: str = "") -> None:
    """Ask before a new file takes the place of `old`, which is then gone. Asks nothing when there is no old one."""
    if old:
        ask_first(
            "replace", f"Replace {old} with {new}?", button="Replace", danger=True,
            because=["The earlier file is deleted. This cannot be undone.", because],
        )


def goes_too(*counts: tuple[int, str]) -> str:
    """What a delete takes along: "Deleted with it: 1 post and 3 comments.", or "" when that is nothing."""
    parts = [counted(count, thing) for count, thing in counts if count]
    return f"Deleted with it: {' and '.join(parts)}." if parts else ""


def read_answers(header: str) -> _Answers:
    """The answers a request carries. Anything malformed counts as no answer, so the question is asked again."""
    try:
        sent = json.loads(unquote(header)) if header else {}
    except ValueError:
        return {}
    if not isinstance(sent, dict) or len(sent) > _MAX_ANSWERS:
        return {}
    return {
        key: {name: text for name, text in answer.items() if isinstance(text, str)}
        for key, answer in sent.items() if isinstance(answer, dict)
    }


def sent_header(name: str) -> str:
    """What the request being handled says in this header, or "". For what goes with every save, so that no route,
    model or function has to pass it on."""
    return (_headers.get() or {}).get(name, "")


@contextmanager
def without_confirmations() -> Iterator[None]:
    """Treat the active block as carrying no confirmation headers (e.g. non-browser MCP calls)."""
    token = _headers.set({})
    try:
        yield
    finally:
        _headers.reset(token)


class HeadersMiddleware:
    """Keeps the headers of a request where `sent_header` finds them, for that request only."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        token = _headers.set({name.decode("latin-1"): value.decode("latin-1") for name, value in reversed(scope["headers"])})
        audit_token = start_audit_auth_note()
        try:
            await self.app(scope, receive, send)
        finally:
            reset_audit_auth_note(audit_token)
            _headers.reset(token)
