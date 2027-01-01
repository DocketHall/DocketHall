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


"""The numbers of migrations. Those from before 1.0 are part of the starting tables now, but cities have them recorded."""

from app import migrations, registry

# The last number that each used before 1.0. Never change these: a city passes over a migration whose number it has recorded.
LAST_BEFORE_1_0 = {
    "shared": 5, "agendas": 3, "codification": 1, "communications": 1, "complaints": 2, "permits": 7, "records": 2,
    "reservations": 1, "spots": 1, "utilities": 3,
}


def numbers(count: int, name: str = "shared") -> list[str]:
    """The first numbers after 1.0 of the shared tables or of a module."""
    first = LAST_BEFORE_1_0.get(name, 0) + 1
    return [f"{n:04}" for n in range(first, first + count)]


def next_version(module_id: str | None = None) -> str:
    """The number of the next migration, as it is written in the list."""
    listed = registry._REGISTERED[module_id].migrations if module_id else migrations.MIGRATIONS
    folded = registry._REGISTERED[module_id].folded if module_id else migrations.FOLDED
    used = len(listed) + sum(len(f.versions) for f in folded)
    return numbers(used + 1, module_id or "shared")[-1]
