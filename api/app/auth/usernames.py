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
"""The one rule for the shape of a username that is not an email address."""
import re

from ..field_errors import field_error

_PLAIN = re.compile(r"[a-zA-Z0-9._-]{2,64}", re.ASCII)


def require_plain_username(username: str) -> None:
    if not _PLAIN.fullmatch(username):
        raise field_error("Username must be 2-64 characters (letters, digits, ., _, -)", "username")
