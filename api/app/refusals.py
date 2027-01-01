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
"""Why something was not done, in words for the person who asked.

A rule raises one of these and knows nothing of HTTP. `answers/refused.py` turns them into an answer to a request;
the assistant and the background jobs catch them and use the same words.
"""

from typing import Any


class Refusal(Exception):
    """What was asked for cannot be done as it was asked. Raise a kind below when one fits."""

    status_code = 400

    def __init__(self, detail: Any, *, status_code: int | None = None, headers: dict[str, str] | None = None):
        """`detail` is a sentence, or the list that `field_error` makes to mark the fields of a form."""
        super().__init__(detail)
        self.detail = detail
        self.headers = headers
        if status_code is not None:
            self.status_code = status_code


class NotSignedIn(Refusal):
    """Nobody is signed in, or the password or code is wrong."""

    status_code = 401


class NotAllowed(Refusal):
    """This person may not do it, or nobody may on this site."""

    status_code = 403


class NotFound(Refusal):
    """There is no such record, or this person may not know that there is one."""

    status_code = 404


class Conflict(Refusal):
    """The record is not in a state that allows it, or somebody else changed it first."""

    status_code = 409


class TooLarge(Refusal):
    status_code = 413


class Unprocessable(Refusal):
    """The file or the value was understood, and is not one that can be used."""

    status_code = 422


class TooMany(Refusal):
    """Asked too often, or too much at once."""

    status_code = 429


class OutsideFailure(Refusal):
    """Another service, such as Stripe, did not do its part."""

    status_code = 502


class Busy(Refusal):
    """It could work a little later."""

    status_code = 503
