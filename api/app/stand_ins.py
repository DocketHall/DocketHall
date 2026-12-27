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
"""The names that logs and records carry where no account did something, or where nobody may learn which one did.

No account may be called so, and one from before this rule is never taken for the one a record names.
"""

SYSTEM = "system"
SERVER = "server"
PLATFORM_ADMIN = "platform_admin"
STRIPE = "stripe"
PUBLIC = "public"
RESIDENT = "resident"
ANONYMOUS = "anonymous"

STAND_INS = frozenset({SYSTEM, SERVER, PLATFORM_ADMIN, STRIPE, PUBLIC, RESIDENT, ANONYMOUS})


def person(name: str) -> str:
    """The username to look for in records, or "" for a name that says nothing about who it was."""
    return "" if name.strip().lower() in STAND_INS else name


def same_person(recorded: str, username: str) -> bool:
    """Whether a record names this account."""
    return bool(person(username)) and recorded == username
