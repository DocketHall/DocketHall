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

from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace

from ..db.rows import Conn

# Recorded when the tables themselves are made: ``0000`` for the shared ones, ``garden_plots:0000`` for a module's.
TABLES_VERSION = "0000"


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


@dataclass(frozen=True)
class Folded:
    """Migrations that are now part of ``TABLES``."""

    versions: tuple[str, ...]
    # The last release that still had them as migrations: what an older city installs first, such as "v2.9.0".
    # None if they were folded before the first release. No release can help a city that lacks those.
    last_release: str | None


def version_of(module_id: str, version: str) -> str:
    """How a module's version is recorded: ``garden_plots:0001``, so that each module counts from 0001."""
    return f"{module_id}:{version}"


def of_module(module_id: str, migrations: Iterable[Migration]) -> list[Migration]:
    """A module's migrations as they are recorded."""
    return [replace(m, version=version_of(module_id, m.version)) for m in migrations]


def folded_of_module(module_id: str, folded: Iterable[Folded]) -> list[Folded]:
    """A module's folded migrations as they are recorded."""
    return [replace(f, versions=tuple(version_of(module_id, v) for v in f.versions)) for f in folded]
