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

"""What the public sign-in endpoints answer, for the generated API description.

Only the fields listed here are sent; see ``app.answers``.
"""

from __future__ import annotations

from ..answers import PublicAnswer


class LoginOut(PublicAnswer):
    """``is_platform_support`` is only there when the platform support account signs in."""

    username: str
    is_platform_support: bool | None = None


class SignedInOut(PublicAnswer):
    username: str
    role: str


class SignedOutOut(PublicAnswer):
    ok: bool


class PasswordResetRequestOut(PublicAnswer):
    ok: bool
    message: str


class PasswordResetCheckOut(PublicAnswer):
    """Whether a reset link still works, and nothing else about the account it is for. ``problem`` is empty when it does.

    ``min_length`` is how long the new password must be, for a link that works.
    """

    problem: str
    min_length: int = 0


class PasswordResetConfirmOut(PublicAnswer):
    ok: bool
    username: str
