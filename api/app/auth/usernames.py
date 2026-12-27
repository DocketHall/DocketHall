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
"""The one rule for the username of a new account: its shape when it is not an email address, and the names nobody may have."""
import re

from ..field_errors import field_error
from ..stand_ins import STAND_INS
from .platform_support import is_reserved_platform_username

_PLAIN = re.compile(r"[a-zA-Z0-9._-]{2,64}", re.ASCII)


def require_plain_username(username: str) -> None:
    if not _PLAIN.fullmatch(username):
        raise field_error("Username must be 2-64 characters (letters, digits, ., _, -)", "username")


def is_reserved_username(username: str) -> bool:
    """Whether the name is the support account's, or one that records carry in place of a person."""
    return username.strip().lower() in STAND_INS or is_reserved_platform_username(username)


def refuse_reserved_username(username: str) -> None:
    if is_reserved_username(username):
        raise field_error("Username is reserved", "username")
