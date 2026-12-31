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
"""The one rule for the username of a new account: its shape when it is not an email address, and the names nobody may have.

Also which name signs in to an account, once its email address was changed.
"""
import re

from ..values.field_errors import field_error
from ..db.rows import Conn
from ..text.stand_ins import STAND_INS
from .platform_support import is_reserved_platform_username

_PLAIN = re.compile(r"[a-zA-Z0-9._-]{2,64}", re.ASCII)


def require_plain_username(username: str) -> None:
    if not _PLAIN.fullmatch(username):
        raise field_error("Username must be 2-64 characters (letters, digits, ., _, -)", "username")


def is_reserved_username(username: str) -> bool:
    """Whether the name is the support account's, or one that records carry in place of a person."""
    return username.strip().lower() in STAND_INS or is_reserved_platform_username(username)


# Many people have their email address as their username. Records name them by it, so it stays when the address
# changes, but from then on only the new address signs in. Without any address the username is all they have.
_SIGNS_IN = "(POSITION('@' IN username) = 0 OR email = '' OR LOWER(username) = LOWER(email))"

# The account that a person means by a username or an email address, which is given twice.
NAMED_ACCOUNT = f"((LOWER(username) = LOWER(%s) AND {_SIGNS_IN}) OR (email <> '' AND LOWER(email) = LOWER(%s)))"


def sign_in_name(username: str, email: str) -> str:
    """What the owner of an account signs in with: the username, or the address where that took its place."""
    return email if "@" in username and email else username


def address_taken(conn: Conn, address: str, *, by_other_than: int = 0) -> bool:
    """Whether another account has this email address, or had it and is still named by it in the city's records."""
    return bool(address) and conn.execute(
        "SELECT 1 FROM users WHERE (LOWER(email) = LOWER(%s) OR LOWER(username) = LOWER(%s)) AND id <> %s",
        (address, address, by_other_than),
    ).fetchone() is not None


def refuse_reserved_username(username: str) -> None:
    if is_reserved_username(username):
        raise field_error("Username is reserved", "username")
