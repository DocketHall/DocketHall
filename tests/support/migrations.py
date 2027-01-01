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


"""The number of the next migration."""

from app import migrations, registry


def next_version(module_id: str | None = None) -> str:
    """As it is written in the shared list, or in this module's."""
    owner = registry._REGISTERED[module_id] if module_id else None
    listed, folded = (owner.migrations, owner.folded) if owner else (migrations.MIGRATIONS, migrations.FOLDED)
    return f"{len(listed) + sum(len(f.versions) for f in folded) + 1:04}"
