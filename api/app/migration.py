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

"""One change to the tables of cities that already exist. `migrations.py` lists and applies them."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from .rows import Conn


@dataclass(frozen=True)
class Migration:
    """A single ordered database migration."""

    version: str
    name: str
    up: str | Callable
    # Also run after restoring a backup made before this migration, because it changes the data and not only the tables.
    repeat_on_restore: bool = False
    # What in the stored data would stop it, described. Asked before an upgrade is deployed, so it must only read.
    check: Callable[[Conn], list[str]] | None = None

    def apply(self, conn: Conn) -> None:
        if callable(self.up):
            self.up(conn)
        else:
            conn.execute(self.up)

    def make_way(self, conn: Conn) -> None:
        """Take away what would refuse rows from before this migration, just before a restore puts them in.

        Only for one with ``repeat_on_restore``: ``apply`` then puts it back.
        """

    def older_columns(self, table: str) -> list[str]:  # noqa: ARG002 - for a migration that takes columns away
        """The columns of this table that ``make_way`` brings back, for a restore to fill from an older backup."""
        return []
