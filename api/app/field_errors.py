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

"""Validation errors that name the form field at fault (WCAG 3.3.1)."""

from fastapi import HTTPException
from psycopg import DataError
from pydantic import ValidationError

# What the request models say when a field is missing. The web app shows it as "Title: this is required".
REQUIRED = "Field required"
REQUIRED_IN_WORDS = "This is required"


def field_error(message: str, *fields: str | tuple[str, ...], status_code: int = 400) -> HTTPException:
    """Same shape as FastAPI's own 422 list, so the web forms can mark the right control.

    Each field is a body key, or a path such as ``("responses", "dates_away")``.
    The message is repeated only once when the list is turned into text.
    """
    detail = []
    for i, field in enumerate(fields):
        path = (field,) if isinstance(field, str) else tuple(field)
        detail.append({"loc": ["body", *path], "msg": message if i == 0 else "", "type": "value_error"})
    return HTTPException(status_code=status_code, detail=detail)


CONTACT_NEEDED = "Enter an email address or a phone number, so that the city can reply to you"


def require_contact(email: str | None, phone: str | None, email_field: str, phone_field: str) -> None:
    """Refuse a request that the city could not answer, on both fields: either one will do.

    Complaints, 311 requests and records requests may be anonymous, and do not ask.
    """
    if not (email or "").strip() and not (phone or "").strip():
        raise field_error(CONTACT_NEEDED, email_field, phone_field)


def error_text(exc: HTTPException) -> str:
    """A refusal in one line, for the assistant and logs. An error about a field starts with the field's key."""
    if not isinstance(exc.detail, list):
        return str(exc.detail)
    return "; ".join(
        f"{item['loc'][-1]}: {REQUIRED_IN_WORDS if item['msg'] == REQUIRED else item['msg']}" for item in exc.detail if item.get("msg")
    )


def first_problem(exc: ValidationError) -> str:
    """What a request model refuses first, in one line, for the assistant. The web app words its own in http.ts."""
    error = exc.errors()[0]
    is_blank = error["type"] == "missing" or (error["type"] == "string_too_short" and error["ctx"]["min_length"] == 1)
    words = REQUIRED_IN_WORDS if is_blank else error["msg"].removeprefix("Value error, ")
    return f"{'.'.join(str(part) for part in error['loc'])}: {words}"


def is_unstorable_text(exc: BaseException) -> bool:
    """Whether a query failed because of a NUL in what was sent: the one character PostgreSQL cannot hold."""
    return isinstance(exc, DataError) and ("NUL" in str(exc) or "\\u0000" in str(exc))
